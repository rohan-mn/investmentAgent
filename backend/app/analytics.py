import math

import numpy as np
import pandas as pd

from app.models import Metrics


TRADING_PERIODS_PER_YEAR = 252


def calculate_metrics(
    frame: pd.DataFrame,
    annual_risk_free_rate: float = 0.0,
) -> Metrics:
    if frame.empty or "value_quote" not in frame:
        return Metrics()

    values = (
        frame[["timestamp", "value_quote"]]
        .dropna()
        .sort_values("timestamp")
        .drop_duplicates("timestamp", keep="last")
        .set_index("timestamp")["value_quote"]
        .astype(float)
    )
    values = values[values > 0]
    if len(values) < 2:
        return Metrics()

    returns = values.pct_change(fill_method=None).replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    total_return = float(values.iloc[-1] / values.iloc[0] - 1.0)

    elapsed_days = max((values.index[-1] - values.index[0]).total_seconds() / 86400, 0)
    years = elapsed_days / 365.25
    cagr = None
    if years > 0 and values.iloc[0] > 0 and values.iloc[-1] > 0:
        cagr = float((values.iloc[-1] / values.iloc[0]) ** (1 / years) - 1)

    periods_per_year = _estimate_periods_per_year(values.index)
    volatility = None
    annualized_return = None
    if len(returns) > 1:
        volatility_value = returns.std(ddof=1) * math.sqrt(periods_per_year)
        volatility = float(volatility_value) if np.isfinite(volatility_value) else None
        annualized_return = float(returns.mean() * periods_per_year)

    drawdown = values / values.cummax() - 1.0
    max_drawdown = float(drawdown.min()) if not drawdown.empty else None

    sharpe = None
    if volatility and volatility > 0 and annualized_return is not None:
        sharpe = float((annualized_return - annual_risk_free_rate) / volatility)

    downside = returns[returns < 0]
    sortino = None
    if len(downside) > 1 and annualized_return is not None:
        downside_deviation = downside.std(ddof=1) * math.sqrt(periods_per_year)
        if np.isfinite(downside_deviation) and downside_deviation > 0:
            sortino = float(
                (annualized_return - annual_risk_free_rate) / downside_deviation
            )

    return Metrics(
        total_return=total_return,
        cagr=cagr,
        annualized_volatility=volatility,
        max_drawdown=max_drawdown,
        sharpe_ratio=sharpe,
        sortino_ratio=sortino,
        best_period_return=float(returns.max()) if not returns.empty else None,
        worst_period_return=float(returns.min()) if not returns.empty else None,
        observation_return_count=int(len(returns)),
    )


def _estimate_periods_per_year(index: pd.DatetimeIndex) -> float:
    if len(index) < 3:
        return float(TRADING_PERIODS_PER_YEAR)

    deltas = index.to_series().diff().dropna().dt.total_seconds()
    median_seconds = float(deltas.median())
    if median_seconds <= 0:
        return float(TRADING_PERIODS_PER_YEAR)

    # Intraday annualization uses approximately 252 trading days x 6.5 hours.
    if median_seconds < 86400:
        observations_per_trading_day = max((6.5 * 3600) / median_seconds, 1.0)
        return float(TRADING_PERIODS_PER_YEAR * observations_per_trading_day)

    # Daily and weekly observations.
    if median_seconds < 3 * 86400:
        return float(TRADING_PERIODS_PER_YEAR)
    if median_seconds < 10 * 86400:
        return 52.0
    return 12.0
