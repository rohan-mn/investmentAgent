import pandas as pd

from app.analytics import calculate_metrics


def test_metrics_for_increasing_series() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2025-01-01", "2025-01-02", "2025-01-03"], utc=True
            ),
            "value_quote": [100.0, 110.0, 121.0],
        }
    )

    metrics = calculate_metrics(frame)

    assert metrics.total_return == pytest.approx(0.21)
    assert metrics.max_drawdown == pytest.approx(0.0)
    assert metrics.observation_return_count == 2


# Kept at the bottom so this file remains readable as a minimal example.
import pytest  # noqa: E402
