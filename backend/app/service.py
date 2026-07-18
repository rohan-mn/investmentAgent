import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx
import numpy as np
import pandas as pd

from app.analytics import calculate_metrics
from app.cache import AsyncTTLCache
from app.config import Settings
from app.exceptions import ProviderError
from app.models import (
    CompareResponse,
    Coverage,
    Currency,
    FundListResponse,
    FundRegistryItem,
    HistoryResponse,
    InstrumentInfo,
    InstrumentType,
    IntervalName,
    LatestPoint,
    Market,
    MarketPoint,
    Normalization,
    ProviderName,
    QueryInfo,
    RangeName,
)
from app.providers.mfapi import (
    fetch_mfapi_history,
    resolve_mfapi_scheme,
    search_mfapi,
)
from app.providers.yahoo import fetch_yahoo_history
from app.time_ranges import RangeWindow, resolve_range


class FundDataService:
    def __init__(
        self,
        settings: Settings,
        registry: dict[str, FundRegistryItem],
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.cache: AsyncTTLCache[HistoryResponse] = AsyncTTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            max_items=1024,
        )
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.request_timeout_seconds),
            headers={"User-Agent": "UnifiedFundsAPI/1.0"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    def list_funds(
        self,
        market: Market | None = None,
        category: str | None = None,
        provider: ProviderName | None = None,
    ) -> FundListResponse:
        items = list(self.registry.values())
        if market is not None:
            items = [item for item in items if item.market == market]
        if category:
            items = [item for item in items if item.category == category]
        if provider is not None:
            items = [item for item in items if item.provider == provider]

        funds = [self._instrument_info(item) for item in items]
        return FundListResponse(count=len(funds), funds=funds)

    def get_fund(self, fund_id: str) -> InstrumentInfo:
        return self._instrument_info(self._entry(fund_id))

    async def mfapi_search(self, query: str) -> list[dict[str, Any]]:
        return await search_mfapi(
            self.client,
            self.settings.mfapi_base_url,
            query,
        )

    async def history(
        self,
        fund_id: str,
        range_name: RangeName,
        quote_currency: Currency,
        normalization: Normalization,
        requested_interval: IntervalName,
        annual_risk_free_rate: float = 0.0,
    ) -> HistoryResponse:
        cache_key = ":".join(
            [
                fund_id,
                range_name.value,
                quote_currency.value,
                normalization.value,
                requested_interval.value,
                f"rf={annual_risk_free_rate:.8f}",
            ]
        )
        cached = await self.cache.get(cache_key)
        if cached is not None:
            return cached

        entry = self._entry(fund_id)
        if not entry.chartable:
            raise ProviderError(
                entry.availability_note
                or f"Historical chart data is not configured for {entry.name}."
            )
        window = resolve_range(range_name, requested_interval, entry.provider)

        resolved_source_id = entry.source_id
        resolved_source_name = entry.name
        upstream_meta: dict[str, Any] = {}

        if entry.provider == ProviderName.YAHOO:
            if not entry.source_id:
                raise ProviderError(f"No Yahoo symbol configured for {entry.id}.")
            frame = await fetch_yahoo_history(
                entry.source_id,
                window.start,
                window.end,
                window.interval,
            )
        else:
            resolved = await resolve_mfapi_scheme(
                self.client,
                self.settings.mfapi_base_url,
                entry,
            )
            resolved_source_id = resolved.scheme_code
            resolved_source_name = resolved.scheme_name
            frame, upstream_meta = await fetch_mfapi_history(
                self.client,
                self.settings.mfapi_base_url,
                resolved.scheme_code,
                window.start.date().isoformat(),
                window.end.date().isoformat(),
            )

        frame = self._trim_to_requested_range(frame, range_name, window)
        frame = await self._apply_currency_conversion(
            frame,
            native_currency=entry.native_currency,
            quote_currency=quote_currency,
            window=window,
        )
        frame = self._apply_normalization(frame, normalization)

        warnings = self._warnings(entry, frame, range_name)
        total_return_available = entry.instrument_type != InstrumentType.BOND

        info = self._instrument_info(
            entry,
            resolved_source_id=resolved_source_id,
            resolved_source_name=resolved_source_name,
        )
        coverage = self._coverage(
            entry,
            frame,
            window,
            total_return_available=total_return_available,
        )
        metrics = calculate_metrics(frame, annual_risk_free_rate)
        series = self._market_points(entry, frame, quote_currency)
        latest = self._latest(frame, entry.native_currency, quote_currency)

        source_updated_at = coverage.last_observation
        if upstream_meta.get("last_updated"):
            parsed = pd.to_datetime(upstream_meta["last_updated"], utc=True, errors="coerce")
            if not pd.isna(parsed):
                source_updated_at = parsed.to_pydatetime()

        response = HistoryResponse(
            instrument=info,
            query=QueryInfo(
                range=range_name,
                requested_interval=requested_interval,
                actual_interval=window.interval,
                quote_currency=quote_currency,
                normalization=normalization,
            ),
            coverage=coverage,
            latest=latest,
            series=series,
            metrics=metrics,
            warnings=warnings,
            source_updated_at=source_updated_at,
            api_generated_at=datetime.now(timezone.utc),
        )
        await self.cache.set(cache_key, response)
        return response

    async def compare(
        self,
        ids: list[str],
        range_name: RangeName,
        quote_currency: Currency,
        normalization: Normalization,
        requested_interval: IntervalName,
        annual_risk_free_rate: float,
    ) -> CompareResponse:
        unique_ids = list(dict.fromkeys(ids))
        if not unique_ids:
            raise ValueError("At least one fund id is required.")
        if len(unique_ids) > 10:
            raise ValueError("A maximum of 10 funds can be compared per request.")

        tasks = [
            self.history(
                fund_id,
                range_name,
                quote_currency,
                normalization,
                requested_interval,
                annual_risk_free_rate,
            )
            for fund_id in unique_ids
        ]
        raw_results = await asyncio.gather(*tasks, return_exceptions=True)

        results: list[HistoryResponse] = []
        errors: dict[str, str] = {}
        for fund_id, result in zip(unique_ids, raw_results, strict=True):
            if isinstance(result, Exception):
                errors[fund_id] = str(result)
            else:
                results.append(result)

        return CompareResponse(
            ids=unique_ids,
            range=range_name,
            quote_currency=quote_currency,
            normalization=normalization,
            results=results,
            errors=errors,
        )

    def _entry(self, fund_id: str) -> FundRegistryItem:
        try:
            return self.registry[fund_id]
        except KeyError as exc:
            raise KeyError(f"Unknown fund id: {fund_id}") from exc

    @staticmethod
    def _instrument_info(
        entry: FundRegistryItem,
        resolved_source_id: str | None = None,
        resolved_source_name: str | None = None,
    ) -> InstrumentInfo:
        return InstrumentInfo(
            id=entry.id,
            name=entry.name,
            category=entry.category,
            instrument_type=entry.instrument_type,
            market=entry.market,
            exchange=entry.exchange,
            native_currency=entry.native_currency,
            timezone=entry.timezone,
            provider=entry.provider,
            source_id=entry.source_id or entry.search_query,
            resolved_source_id=resolved_source_id,
            resolved_source_name=resolved_source_name,
            value_type=entry.value_type,
            benchmark=entry.benchmark,
            notes=entry.notes,
            chartable=entry.chartable,
            availability_note=entry.availability_note,
        )

    @staticmethod
    def _trim_to_requested_range(
        frame: pd.DataFrame,
        range_name: RangeName,
        window: RangeWindow,
    ) -> pd.DataFrame:
        frame = frame.sort_values("timestamp").drop_duplicates(
            "timestamp", keep="last"
        )
        if frame.empty:
            return frame

        if range_name == RangeName.ONE_DAY:
            latest_date = frame["timestamp"].dt.date.max()
            return frame[frame["timestamp"].dt.date == latest_date].reset_index(drop=True)

        if range_name == RangeName.FIVE_DAYS:
            trading_dates = list(dict.fromkeys(frame["timestamp"].dt.date.tolist()))[-5:]
            return frame[frame["timestamp"].dt.date.isin(trading_dates)].reset_index(drop=True)

        if range_name == RangeName.MAX:
            return frame.reset_index(drop=True)

        cutoff_map = {
            RangeName.ONE_MONTH: pd.DateOffset(months=1),
            RangeName.THREE_MONTHS: pd.DateOffset(months=3),
            RangeName.SIX_MONTHS: pd.DateOffset(months=6),
            RangeName.ONE_YEAR: pd.DateOffset(years=1),
            RangeName.THREE_YEARS: pd.DateOffset(years=3),
            RangeName.FIVE_YEARS: pd.DateOffset(years=5),
            RangeName.TEN_YEARS: pd.DateOffset(years=10),
        }
        cutoff = pd.Timestamp(window.end) - cutoff_map[range_name]
        return frame[frame["timestamp"] >= cutoff].reset_index(drop=True)

    async def _apply_currency_conversion(
        self,
        frame: pd.DataFrame,
        native_currency: Currency,
        quote_currency: Currency,
        window: RangeWindow,
    ) -> pd.DataFrame:
        converted = frame.copy().sort_values("timestamp")

        if native_currency == quote_currency:
            converted["fx_rate"] = 1.0
            converted["value_quote"] = converted["value_native"].astype(float)
            return converted

        if {native_currency, quote_currency} != {Currency.USD, Currency.INR}:
            raise ProviderError(
                f"Unsupported currency conversion: {native_currency} to {quote_currency}."
            )

        fx_interval = window.interval if window.is_intraday else "1d"
        fx = await fetch_yahoo_history(
            "INR=X",
            window.start,
            window.end,
            fx_interval,
        )
        fx = fx[["timestamp", "value_native"]].rename(
            columns={"value_native": "usd_inr"}
        )
        fx = fx.sort_values("timestamp").dropna()

        tolerance = pd.Timedelta("3D" if window.is_intraday else "7D")
        joined = pd.merge_asof(
            converted.sort_values("timestamp"),
            fx,
            on="timestamp",
            direction="backward",
            tolerance=tolerance,
        )
        joined["usd_inr"] = joined["usd_inr"].ffill().bfill()
        joined = joined.dropna(subset=["usd_inr"])
        if joined.empty:
            raise ProviderError("Could not align the fund series with USD/INR history.")

        if native_currency == Currency.USD and quote_currency == Currency.INR:
            joined["fx_rate"] = joined["usd_inr"].astype(float)
        else:
            joined["fx_rate"] = 1.0 / joined["usd_inr"].astype(float)

        joined["value_quote"] = (
            joined["value_native"].astype(float) * joined["fx_rate"]
        )
        return joined.drop(columns=["usd_inr"])

    @staticmethod
    def _apply_normalization(
        frame: pd.DataFrame,
        normalization: Normalization,
    ) -> pd.DataFrame:
        result = frame.copy()
        result["normalized_value"] = np.nan
        if normalization == Normalization.BASE_100 and not result.empty:
            first = result["value_quote"].dropna()
            if not first.empty and first.iloc[0] != 0:
                result["normalized_value"] = (
                    result["value_quote"].astype(float) / float(first.iloc[0]) * 100.0
                )
        return result

    @staticmethod
    def _coverage(
        entry: FundRegistryItem,
        frame: pd.DataFrame,
        window: RangeWindow,
        total_return_available: bool,
    ) -> Coverage:
        first = None
        last = None
        if not frame.empty:
            first = frame["timestamp"].iloc[0].to_pydatetime()
            last = frame["timestamp"].iloc[-1].to_pydatetime()
        return Coverage(
            first_observation=first,
            last_observation=last,
            observation_count=int(len(frame)),
            intraday_available=entry.provider == ProviderName.YAHOO,
            ohlcv_available=entry.provider == ProviderName.YAHOO,
            nav_available=entry.provider == ProviderName.MFAPI,
            total_return_available=total_return_available,
        )

    @staticmethod
    def _latest(
        frame: pd.DataFrame,
        native_currency: Currency,
        quote_currency: Currency,
    ) -> LatestPoint | None:
        if frame.empty:
            return None
        row = frame.iloc[-1]
        return LatestPoint(
            timestamp=row["timestamp"].to_pydatetime(),
            value_native=float(row["value_native"]),
            value_quote=float(row["value_quote"]),
            currency_native=native_currency,
            currency_quote=quote_currency,
            fx_rate=float(row["fx_rate"]),
        )

    @staticmethod
    def _market_points(
        entry: FundRegistryItem,
        frame: pd.DataFrame,
        quote_currency: Currency,
    ) -> list[MarketPoint]:
        def optional_float(value: Any) -> float | None:
            if value is None or pd.isna(value):
                return None
            number = float(value)
            return number if np.isfinite(number) else None

        points: list[MarketPoint] = []
        for _, row in frame.iterrows():
            points.append(
                MarketPoint(
                    timestamp=row["timestamp"].to_pydatetime(),
                    open=optional_float(row.get("open")),
                    high=optional_float(row.get("high")),
                    low=optional_float(row.get("low")),
                    close=optional_float(row.get("close")),
                    adjusted_close=optional_float(row.get("adjusted_close")),
                    nav=optional_float(row.get("nav")),
                    volume=optional_float(row.get("volume")),
                    distribution=optional_float(row.get("distribution")),
                    value_native=float(row["value_native"]),
                    currency_native=entry.native_currency,
                    fx_rate=float(row["fx_rate"]),
                    value_quote=float(row["value_quote"]),
                    currency_quote=quote_currency,
                    normalized_value=optional_float(row.get("normalized_value")),
                    source=entry.provider,
                )
            )
        return points

    @staticmethod
    def _warnings(
        entry: FundRegistryItem,
        frame: pd.DataFrame,
        range_name: RangeName,
    ) -> list[str]:
        warnings: list[str] = []
        if entry.provider == ProviderName.MFAPI and range_name in {
            RangeName.ONE_DAY,
            RangeName.FIVE_DAYS,
        }:
            warnings.append(
                "Mutual funds publish one NAV per business day; intraday OHLCV is unavailable."
            )
        if entry.instrument_type == InstrumentType.BOND:
            warnings.append(
                "SGB metrics are exchange-price returns only and exclude coupon cash flows."
            )
        if entry.id in {"ibit", "fbtc"} and range_name in {
            RangeName.FIVE_YEARS,
            RangeName.TEN_YEARS,
            RangeName.MAX,
        }:
            warnings.append(
                "The requested history predates this ETF; only available observations are returned."
            )
        if len(frame) < 2:
            warnings.append("Too few observations are available for most analytics.")
        return warnings
