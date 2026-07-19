from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from investment_risk_advisor.settings import Settings

from .benchmark import calculate_benchmark_metrics
from .comparisons import build_comparisons
from .metrics import calculate_metrics
from .registry_client import BackendClient
from .repository import Repository
from .schemas import FundRiskReport, RiskRunSummary
from .scoring import calculate_risk_score, load_policy


class RiskEngineService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.repository = Repository(settings.db_path)
        self.policy = load_policy(settings.risk_policy_path)
        self.benchmark_proxies = json.loads(
            settings.benchmark_proxies_path.read_text(encoding="utf-8")
        ).get("proxies", {})

    async def run(
        self,
        fund_ids: list[str] | None = None,
    ) -> RiskRunSummary:
        started = datetime.now(UTC)
        run_id = str(uuid.uuid4())
        self.repository.start_run(run_id, started.isoformat())
        client = BackendClient(
            self.settings.backend_base_url,
            self.settings.request_timeout_seconds,
        )

        reports: list[FundRiskReport] = []
        return_series: dict[str, pd.Series] = {}
        errors: dict[str, str] = {}
        try:
            all_funds = await client.list_funds()
            selected = [
                fund
                for fund in all_funds
                if (fund_ids is None or fund["id"] in set(fund_ids))
            ]
            missing_requested = (
                sorted(set(fund_ids) - {fund["id"] for fund in all_funds})
                if fund_ids
                else []
            )
            for fund_id in missing_requested:
                errors[fund_id] = "unknown_fund_id"

            semaphore = asyncio.Semaphore(self.settings.max_concurrency)

            async def fetch_one(fund):
                if not fund.get("chartable", True):
                    raise ValueError(
                        fund.get("availability_note")
                        or "fund is not configured for history"
                    )
                async with semaphore:
                    analysis_payload, analysis_frame = await client.history(
                        fund["id"],
                        self.settings.analysis_currency,
                        self.settings.annual_risk_free_rate,
                    )
                    native_payload = None
                    native_frame = None
                    if (
                        self.settings.native_currency_view
                        and fund.get("native_currency") != self.settings.analysis_currency
                    ):
                        native_payload, native_frame = await client.history(
                            fund["id"],
                            fund["native_currency"],
                            self.settings.annual_risk_free_rate,
                        )
                    return fund, analysis_payload, analysis_frame, native_payload, native_frame

            raw = await asyncio.gather(
                *(fetch_one(fund) for fund in selected),
                return_exceptions=True,
            )

            fetched: dict[str, tuple] = {}
            for fund, result in zip(selected, raw, strict=True):
                if isinstance(result, Exception):
                    errors[fund["id"]] = f"{type(result).__name__}: {result}"
                else:
                    fetched[fund["id"]] = result

            metrics_cache: dict[str, tuple] = {}
            for fund_id, (
                fund,
                payload,
                frame,
                native_payload,
                native_frame,
            ) in fetched.items():
                metrics_cache[fund_id] = calculate_metrics(
                    frame,
                    annual_risk_free_rate=self.settings.annual_risk_free_rate,
                    min_observations=self.settings.min_observations,
                    stale_after_days=self.settings.stale_after_days,
                )

            for fund_id, (
                fund,
                payload,
                frame,
                native_payload,
                native_frame,
            ) in fetched.items():
                quality, returns, risk, adjusted, series_returns = metrics_cache[fund_id]
                return_series[fund_id] = series_returns

                benchmark_metrics = None
                proxy = self.benchmark_proxies.get(fund_id)
                if proxy and proxy["fund_id"] in metrics_cache:
                    benchmark_returns = metrics_cache[proxy["fund_id"]][4]
                    benchmark_metrics = calculate_benchmark_metrics(
                        series_returns,
                        benchmark_returns,
                        benchmark_fund_id=proxy["fund_id"],
                        proxy_quality=proxy["quality"],
                        proxy_reason=proxy["reason"],
                        annual_risk_free_rate=self.settings.annual_risk_free_rate,
                    )

                score = calculate_risk_score(
                    fund,
                    quality,
                    returns,
                    risk,
                    adjusted,
                    self.policy,
                )

                native_metrics = None
                if native_frame is not None and not native_frame.empty:
                    n_quality, n_returns, n_risk, n_adjusted, _ = calculate_metrics(
                        native_frame,
                        annual_risk_free_rate=self.settings.annual_risk_free_rate,
                        min_observations=self.settings.min_observations,
                        stale_after_days=self.settings.stale_after_days,
                    )
                    native_metrics = {
                        "currency": fund["native_currency"],
                        "data_quality": n_quality.model_dump(mode="json"),
                        "returns": n_returns.model_dump(mode="json"),
                        "risk": n_risk.model_dump(mode="json"),
                        "risk_adjusted": n_adjusted.model_dump(mode="json"),
                    }

                report = FundRiskReport(
                    run_id=run_id,
                    fund_id=fund_id,
                    name=fund["name"],
                    category=fund["category"],
                    instrument_type=fund["instrument_type"],
                    market=fund["market"],
                    benchmark_label=fund.get("benchmark"),
                    source_id=fund.get("source_id"),
                    description=(
                        fund.get("description")
                        or fund.get("objective")
                        or fund.get("investment_objective")
                    ),
                    registry_metadata={
                        key: fund.get(key)
                        for key in (
                            "description",
                            "objective",
                            "investment_objective",
                            "fund_house",
                            "issuer",
                            "provider",
                            "benchmark",
                            "instrument_type",
                            "market",
                            "category",
                        )
                        if fund.get(key) is not None
                    },
                    analysis_currency=self.settings.analysis_currency,
                    native_currency=fund["native_currency"],
                    generated_at=datetime.now(UTC),
                    data_quality=quality,
                    returns=returns,
                    risk=risk,
                    risk_adjusted=adjusted,
                    benchmark_metrics=benchmark_metrics,
                    risk_score=score,
                    warnings=list(
                        dict.fromkeys(
                            payload.get("warnings", [])
                            + quality.warnings
                            + [
                                "risk_score_is_not_a_probability_of_loss",
                                "historical_metrics_do_not_predict_future_returns",
                            ]
                        )
                    ),
                    native_currency_metrics=native_metrics,
                )
                self.repository.save_fund_report(report)
                reports.append(report)

            comparison_created = False
            if reports:
                comparison = build_comparisons(
                    run_id=run_id,
                    reports=reports,
                    return_series=return_series,
                )
                self.repository.save_comparison(comparison)
                comparison_created = True

            summary = RiskRunSummary(
                run_id=run_id,
                started_at=started,
                finished_at=datetime.now(UTC),
                requested_fund_ids=fund_ids,
                funds_discovered=len(selected),
                reports_created=len(reports),
                reports_failed=len(errors),
                comparison_created=comparison_created,
                errors=errors,
            )
            self.repository.finish_run(summary)
            return summary
        finally:
            await client.close()
