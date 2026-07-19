from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from investment_risk_advisor.risk_engine.metrics import calculate_metrics


def frame_from_prices(prices):
    start = datetime(2022, 1, 1, tzinfo=UTC)
    return pd.DataFrame(
        {
            "timestamp": [start + timedelta(days=i) for i in range(len(prices))],
            "value": prices,
            "volume": [None] * len(prices),
        }
    )


def test_metrics_detect_drawdown_and_recovery():
    prices = list(np.linspace(100, 150, 100))
    prices += list(np.linspace(150, 90, 40))
    prices += list(np.linspace(90, 170, 160))
    quality, returns, risk, adjusted, series = calculate_metrics(
        frame_from_prices(prices),
        annual_risk_free_rate=0.05,
        min_observations=60,
        stale_after_days=10000,
    )
    assert quality.sufficient_for_core_metrics
    assert risk.max_drawdown is not None
    assert risk.max_drawdown < -0.35
    assert returns.total_return is not None
    assert len(series) == len(prices) - 1


def test_constant_growth_has_low_drawdown():
    prices = np.cumprod(np.repeat(1.0005, 800)) * 100
    _, _, risk, adjusted, _ = calculate_metrics(
        frame_from_prices(prices),
        annual_risk_free_rate=0.02,
        min_observations=60,
        stale_after_days=10000,
    )
    assert risk.max_drawdown == 0
    assert risk.annualized_volatility is not None
    assert risk.annualized_volatility < 0.001
