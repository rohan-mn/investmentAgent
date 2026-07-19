from __future__ import annotations

from math import sqrt

import numpy as np
import pandas as pd

from .metrics import TRADING_PERIODS_PER_YEAR, _finite
from .schemas import BenchmarkMetrics


def calculate_benchmark_metrics(
    fund_returns: pd.Series,
    benchmark_returns: pd.Series,
    benchmark_fund_id: str,
    proxy_quality: str,
    proxy_reason: str,
    annual_risk_free_rate: float,
) -> BenchmarkMetrics | None:
    aligned = pd.concat(
        [fund_returns.rename("fund"), benchmark_returns.rename("benchmark")],
        axis=1,
        join="inner",
    ).dropna()
    if len(aligned) < 60:
        return None

    fund = aligned["fund"]
    bench = aligned["benchmark"]
    variance = float(bench.var(ddof=1))
    covariance = float(fund.cov(bench))
    beta = covariance / variance if variance > 0 else None
    corr = float(fund.corr(bench))
    r_squared = corr * corr if np.isfinite(corr) else None

    daily_rf = (1.0 + annual_risk_free_rate) ** (1 / TRADING_PERIODS_PER_YEAR) - 1.0
    alpha_daily = None
    if beta is not None:
        alpha_daily = (fund.mean() - daily_rf) - beta * (bench.mean() - daily_rf)

    active = fund - bench
    tracking_error = float(active.std(ddof=1) * sqrt(TRADING_PERIODS_PER_YEAR))
    information_ratio = (
        float(active.mean() * TRADING_PERIODS_PER_YEAR / tracking_error)
        if tracking_error > 0
        else None
    )

    upside = aligned.loc[bench > 0]
    downside = aligned.loc[bench < 0]
    upside_capture = None
    downside_capture = None
    if not upside.empty and abs(upside["benchmark"].mean()) > 1e-12:
        upside_capture = float(upside["fund"].mean() / upside["benchmark"].mean())
    if not downside.empty and abs(downside["benchmark"].mean()) > 1e-12:
        downside_capture = float(downside["fund"].mean() / downside["benchmark"].mean())

    return BenchmarkMetrics(
        benchmark_fund_id=benchmark_fund_id,
        proxy_quality=proxy_quality,
        proxy_reason=proxy_reason,
        aligned_observations=int(len(aligned)),
        correlation=_finite(corr),
        beta=_finite(beta),
        alpha_annualized=_finite(alpha_daily * TRADING_PERIODS_PER_YEAR) if alpha_daily is not None else None,
        r_squared=_finite(r_squared),
        tracking_error=_finite(tracking_error),
        information_ratio=_finite(information_ratio),
        upside_capture_ratio=_finite(upside_capture),
        downside_capture_ratio=_finite(downside_capture),
    )
