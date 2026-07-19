from __future__ import annotations

import json
from pathlib import Path

from .schemas import (
    DataQuality,
    ReturnMetrics,
    RiskAdjustedMetrics,
    RiskLevel,
    RiskMetrics,
    RiskScore,
    ScoreComponent,
)


def load_policy(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize(value: float | None, low: float, high: float) -> float:
    if value is None:
        return 50.0
    if high <= low:
        return 50.0
    return max(0.0, min(100.0, (value - low) / (high - low) * 100.0))


def _risk_level(score: float, levels: list[dict]) -> RiskLevel:
    name = "low"
    for item in sorted(levels, key=lambda item: item["minimum"]):
        if score >= float(item["minimum"]):
            name = item["name"]
    return RiskLevel(name)


def risk_class_for(fund: dict, policy: dict) -> str:
    overrides = policy.get("fund_risk_class_overrides", {})
    if fund["id"] in overrides:
        return overrides[fund["id"]]
    defaults = policy.get("category_default_risk_class", {})
    return defaults.get(fund.get("category"), "unknown")


def quality_score(
    returns: ReturnMetrics,
    adjusted: RiskAdjustedMetrics,
    quality: DataQuality,
) -> float:
    def bounded(value: float | None, low: float, high: float) -> float:
        if value is None:
            return 30.0
        return max(0.0, min(100.0, (value - low) / (high - low) * 100.0))

    sharpe = bounded(adjusted.sharpe_ratio, -0.5, 1.5)
    sortino = bounded(adjusted.sortino_ratio, -0.5, 2.0)
    calmar = bounded(adjusted.calmar_ratio, -0.25, 1.5)
    positive_months = bounded(returns.positive_month_ratio, 0.35, 0.70)
    return round(
        max(
            0.0,
            min(
                100.0,
                (0.30 * sharpe + 0.25 * sortino + 0.20 * calmar + 0.15 * positive_months)
                * (0.75 + 0.25 * quality.score),
            ),
        ),
        2,
    )


def calculate_risk_score(
    fund: dict,
    quality: DataQuality,
    returns: ReturnMetrics,
    risk: RiskMetrics,
    adjusted: RiskAdjustedMetrics,
    policy: dict,
) -> RiskScore:
    risk_class = risk_class_for(fund, policy)
    class_policy = policy["risk_classes"].get(
        risk_class,
        policy["risk_classes"]["unknown"],
    )
    scales = policy["metric_scales"]
    weights = policy["component_weights"]

    tail_shape = 0.0
    if risk.skewness is not None and risk.skewness < 0:
        tail_shape += abs(risk.skewness)
    if risk.excess_kurtosis is not None and risk.excess_kurtosis > 0:
        tail_shape += min(5.0, risk.excess_kurtosis) / 2.0

    values = {
        "annualized_volatility": risk.annualized_volatility,
        "max_drawdown": abs(risk.max_drawdown) if risk.max_drawdown is not None else None,
        "cvar_95": abs(risk.historical_cvar_95) if risk.historical_cvar_95 is not None else None,
        "downside_deviation": risk.downside_deviation,
        "ulcer_index": risk.ulcer_index,
        "tail_shape": tail_shape,
        "data_quality": 1.0 - quality.score,
    }
    scale_names = {
        "annualized_volatility": "annualized_volatility",
        "max_drawdown": "max_drawdown_loss",
        "cvar_95": "cvar_95_loss",
        "downside_deviation": "downside_deviation",
        "ulcer_index": "ulcer_index",
        "tail_shape": "tail_shape",
        "data_quality": "data_quality_penalty",
    }

    components: list[ScoreComponent] = []
    weighted_total = 0.0
    for name, value in values.items():
        scale = scales[scale_names[name]]
        normalized = _normalize(value, float(scale["low"]), float(scale["high"]))
        weight = float(weights[name])
        points = normalized * weight
        weighted_total += points
        components.append(
            ScoreComponent(
                name=name,
                raw_value=value,
                normalized_risk=round(normalized, 2),
                weight=weight,
                weighted_points=round(points, 2),
            )
        )

    structural_floor = float(class_policy["structural_floor"])
    structural_addition = float(class_policy["structural_addition"])
    score = max(structural_floor, min(100.0, weighted_total + structural_addition))

    flags = list(dict.fromkeys(class_policy.get("flags", [])))
    if risk.max_drawdown is not None and risk.max_drawdown <= -0.40:
        flags.append("historically_severe_drawdown")
    if risk.annualized_volatility is not None and risk.annualized_volatility >= 0.30:
        flags.append("historically_high_volatility")
    if risk.skewness is not None and risk.skewness <= -1.0:
        flags.append("negative_tail_asymmetry")
    if quality.history_years is not None and quality.history_years < 1:
        flags.append("short_history")
    if fund.get("instrument_type") == "fund_of_fund":
        flags.append("fund_of_funds_layering_risk")
    if fund.get("benchmark"):
        flags.append("benchmark_label_requires_tracking_metadata")

    unmeasured = [
        "expense_ratio_and_total_cost",
        "underlying_holdings_and_concentration",
        "assets_under_management",
        "bid_ask_spread_and_market_liquidity",
        "tracking_difference",
        "taxation_and_exit_load",
    ]
    if risk_class == "liquid_debt":
        unmeasured.extend(
            [
                "portfolio_credit_quality",
                "modified_duration",
                "issuer_concentration",
                "mark_to_market_and_redemption_liquidity",
            ]
        )
    if risk_class == "crypto":
        unmeasured.extend(
            [
                "custody_and_counterparty_risk",
                "regulatory_change_risk",
                "creation_redemption_and_premium_discount_risk",
            ]
        )

    explanation = (
        f"Score combines observed volatility, drawdown, tail loss, downside risk, "
        f"ulcer index, return-distribution shape and data quality. The {risk_class} "
        f"class imposes a structural floor of {structural_floor:.0f} and adds "
        f"{structural_addition:.0f} points. Unmeasured product risks are listed "
        "separately and are not treated as zero."
    )

    return RiskScore(
        score=round(score, 2),
        level=_risk_level(score, policy["risk_levels"]),
        risk_class=risk_class,
        structural_floor=structural_floor,
        structural_addition=structural_addition,
        quality_score=quality_score(returns, adjusted, quality),
        components=components,
        flags=sorted(set(flags)),
        unmeasured_risks=sorted(set(unmeasured)),
        explanation=explanation,
    )
