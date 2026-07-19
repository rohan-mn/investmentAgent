from __future__ import annotations

from datetime import UTC, datetime
from math import sqrt

import numpy as np
import pandas as pd

from .schemas import (
    DataQuality,
    ReturnMetrics,
    RiskAdjustedMetrics,
    RiskMetrics,
    RollingStats,
)


TRADING_PERIODS_PER_YEAR = 252


def _finite(value) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if np.isfinite(number) else None


def prepare_series(frame: pd.DataFrame) -> pd.Series:
    if frame.empty:
        return pd.Series(dtype=float)
    series = pd.Series(
        frame["value"].to_numpy(dtype=float),
        index=pd.DatetimeIndex(frame["timestamp"]),
        name="value",
    )
    return series[~series.index.duplicated(keep="last")].sort_index().dropna()


def daily_returns(values: pd.Series) -> pd.Series:
    if len(values) < 2:
        return pd.Series(dtype=float)
    returns = values.pct_change(fill_method=None)
    returns = returns.replace([np.inf, -np.inf], np.nan).dropna()
    return returns


def trailing_return(values: pd.Series, offset: pd.DateOffset) -> float | None:
    if len(values) < 2:
        return None
    end_date = values.index[-1]
    cutoff = end_date - offset
    prior = values.loc[values.index <= cutoff]
    if prior.empty or prior.iloc[-1] == 0:
        return None
    return _finite(values.iloc[-1] / prior.iloc[-1] - 1.0)


def cagr(values: pd.Series) -> float | None:
    if len(values) < 2 or values.iloc[0] <= 0 or values.iloc[-1] <= 0:
        return None
    elapsed_days = (values.index[-1] - values.index[0]).total_seconds() / 86400
    years = elapsed_days / 365.2425
    if years < 0.25:
        return None
    return _finite((values.iloc[-1] / values.iloc[0]) ** (1.0 / years) - 1.0)


def monthly_returns(values: pd.Series) -> pd.Series:
    if values.empty:
        return pd.Series(dtype=float)
    monthly = values.resample("ME").last().pct_change(fill_method=None).dropna()
    return monthly.replace([np.inf, -np.inf], np.nan).dropna()


def rolling_return_stats(
    values: pd.Series,
    days: int,
    label: str,
) -> RollingStats:
    if len(values) < 2:
        return RollingStats(window=label, observations=0)
    shifted = values.shift(days)
    raw = values / shifted - 1.0
    raw = raw.replace([np.inf, -np.inf], np.nan).dropna()
    if days > TRADING_PERIODS_PER_YEAR:
        raw = (1.0 + raw) ** (TRADING_PERIODS_PER_YEAR / days) - 1.0
    if raw.empty:
        return RollingStats(window=label, observations=0)
    return RollingStats(
        window=label,
        observations=int(len(raw)),
        minimum=_finite(raw.min()),
        median=_finite(raw.median()),
        maximum=_finite(raw.max()),
        positive_ratio=_finite((raw > 0).mean()),
    )


def drawdown_metrics(values: pd.Series) -> tuple[float | None, float | None, int | None, int | None, float | None]:
    if values.empty:
        return None, None, None, None, None
    peaks = values.cummax()
    drawdowns = values / peaks - 1.0
    max_dd = _finite(drawdowns.min())
    current_dd = _finite(drawdowns.iloc[-1])
    ulcer = _finite(np.sqrt(np.mean(np.square(drawdowns.to_numpy(dtype=float)))))

    underwater = drawdowns < -1e-12
    max_duration = 0
    current_duration = 0
    start = None
    durations: list[int] = []
    for timestamp, is_underwater in underwater.items():
        if is_underwater and start is None:
            start = timestamp
        elif not is_underwater and start is not None:
            durations.append(max(0, int((timestamp - start).days)))
            start = None
    if start is not None:
        current_duration = max(0, int((underwater.index[-1] - start).days))
        durations.append(current_duration)
    if durations:
        max_duration = max(durations)
    return max_dd, current_dd, max_duration, current_duration, ulcer


def data_quality(
    values: pd.Series,
    min_observations: int,
    stale_after_days: int,
    now: datetime | None = None,
) -> DataQuality:
    now = now or datetime.now(UTC)
    returns_count = max(0, len(values) - 1)
    first = values.index[0].to_pydatetime() if not values.empty else None
    last = values.index[-1].to_pydatetime() if not values.empty else None
    years = None
    stale_days = None
    warnings: list[str] = []

    if first and last:
        years = max(0.0, (last - first).total_seconds() / (365.2425 * 86400))
        stale_days = max(0, int((now - last).total_seconds() / 86400))

    if returns_count < min_observations:
        warnings.append("insufficient_observations_for_core_metrics")
    if years is None or years < 1:
        warnings.append("history_shorter_than_one_year")
    elif years < 3:
        warnings.append("history_shorter_than_three_years")
    if stale_days is not None and stale_days > stale_after_days:
        warnings.append("latest_observation_is_stale")

    observation_component = min(1.0, returns_count / max(min_observations, 1))
    history_component = min(1.0, (years or 0.0) / 3.0)
    stale_component = 1.0 if stale_days is None else max(
        0.0, 1.0 - max(0, stale_days - stale_after_days) / 30.0
    )
    score = float(
        0.45 * observation_component
        + 0.40 * history_component
        + 0.15 * stale_component
    )
    return DataQuality(
        observation_count=int(len(values)),
        return_observation_count=returns_count,
        first_observation=first,
        last_observation=last,
        history_years=_finite(years),
        stale_days=stale_days,
        sufficient_for_core_metrics=returns_count >= min_observations,
        sufficient_for_three_year_metrics=(years or 0) >= 3,
        score=max(0.0, min(1.0, score)),
        warnings=warnings,
    )


def calculate_metrics(
    frame: pd.DataFrame,
    annual_risk_free_rate: float,
    min_observations: int,
    stale_after_days: int,
) -> tuple[DataQuality, ReturnMetrics, RiskMetrics, RiskAdjustedMetrics, pd.Series]:
    values = prepare_series(frame)
    returns = daily_returns(values)
    quality = data_quality(
        values,
        min_observations=min_observations,
        stale_after_days=stale_after_days,
    )
    months = monthly_returns(values)

    trailing = {
        "1m": trailing_return(values, pd.DateOffset(months=1)),
        "3m": trailing_return(values, pd.DateOffset(months=3)),
        "6m": trailing_return(values, pd.DateOffset(months=6)),
        "1y": trailing_return(values, pd.DateOffset(years=1)),
        "3y": trailing_return(values, pd.DateOffset(years=3)),
        "5y": trailing_return(values, pd.DateOffset(years=5)),
        "10y": trailing_return(values, pd.DateOffset(years=10)),
    }

    total = None
    if len(values) >= 2 and values.iloc[0] != 0:
        total = _finite(values.iloc[-1] / values.iloc[0] - 1.0)

    annualized_mean = _finite(returns.mean() * TRADING_PERIODS_PER_YEAR) if not returns.empty else None
    volatility = _finite(returns.std(ddof=1) * sqrt(TRADING_PERIODS_PER_YEAR)) if len(returns) >= 2 else None

    daily_mar = (1.0 + annual_risk_free_rate) ** (1 / TRADING_PERIODS_PER_YEAR) - 1.0
    downside = np.minimum(returns.to_numpy(dtype=float) - daily_mar, 0.0)
    downside_deviation = (
        _finite(np.sqrt(np.mean(np.square(downside))) * sqrt(TRADING_PERIODS_PER_YEAR))
        if len(downside)
        else None
    )

    max_dd, current_dd, max_duration, current_duration, ulcer = drawdown_metrics(values)

    var95 = _finite(returns.quantile(0.05)) if not returns.empty else None
    var99 = _finite(returns.quantile(0.01)) if not returns.empty else None
    cvar95 = _finite(returns[returns <= var95].mean()) if var95 is not None else None
    cvar99 = _finite(returns[returns <= var99].mean()) if var99 is not None else None

    sharpe = None
    if volatility and volatility > 0 and annualized_mean is not None:
        sharpe = _finite((annualized_mean - annual_risk_free_rate) / volatility)

    sortino = None
    if downside_deviation and downside_deviation > 0 and annualized_mean is not None:
        sortino = _finite((annualized_mean - annual_risk_free_rate) / downside_deviation)

    annualized_growth = cagr(values)
    calmar = None
    if max_dd is not None and max_dd < 0 and annualized_growth is not None:
        calmar = _finite(annualized_growth / abs(max_dd))

    return_metrics = ReturnMetrics(
        total_return=total,
        cagr=annualized_growth,
        trailing_returns=trailing,
        annualized_return_arithmetic=annualized_mean,
        best_daily_return=_finite(returns.max()) if not returns.empty else None,
        worst_daily_return=_finite(returns.min()) if not returns.empty else None,
        best_month_return=_finite(months.max()) if not months.empty else None,
        worst_month_return=_finite(months.min()) if not months.empty else None,
        positive_daily_ratio=_finite((returns > 0).mean()) if not returns.empty else None,
        positive_month_ratio=_finite((months > 0).mean()) if not months.empty else None,
        rolling_returns=[
            rolling_return_stats(values, 63, "3m"),
            rolling_return_stats(values, 126, "6m"),
            rolling_return_stats(values, 252, "1y"),
            rolling_return_stats(values, 756, "3y_annualized"),
        ],
    )
    risk_metrics = RiskMetrics(
        annualized_volatility=volatility,
        downside_deviation=downside_deviation,
        max_drawdown=max_dd,
        current_drawdown=current_dd,
        max_drawdown_duration_days=max_duration,
        current_drawdown_duration_days=current_duration,
        historical_var_95=var95,
        historical_cvar_95=cvar95,
        historical_var_99=var99,
        historical_cvar_99=cvar99,
        skewness=_finite(returns.skew()) if len(returns) >= 3 else None,
        excess_kurtosis=_finite(returns.kurt()) if len(returns) >= 4 else None,
        ulcer_index=ulcer,
    )
    adjusted = RiskAdjustedMetrics(
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        calmar_ratio=calmar,
    )
    return quality, return_metrics, risk_metrics, adjusted, returns
