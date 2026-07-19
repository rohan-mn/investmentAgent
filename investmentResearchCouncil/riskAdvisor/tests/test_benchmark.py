import numpy as np
import pandas as pd

from investment_risk_advisor.risk_engine.benchmark import calculate_benchmark_metrics


def test_identical_series_has_beta_one():
    index = pd.date_range("2020-01-01", periods=500, freq="B", tz="UTC")
    values = pd.Series(np.sin(np.arange(500) / 20) * 0.005 + 0.0003, index=index)
    result = calculate_benchmark_metrics(
        values,
        values,
        "benchmark",
        "strong",
        "same index",
        0.03,
    )
    assert result is not None
    assert abs(result.beta - 1) < 1e-9
    assert abs(result.correlation - 1) < 1e-9
    assert result.tracking_error < 1e-9
