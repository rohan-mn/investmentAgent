from datetime import UTC, datetime

import numpy as np
import pandas as pd

from investment_risk_advisor.risk_engine.comparisons import build_comparisons
from investment_risk_advisor.risk_engine.schemas import (
    DataQuality,
    FundRiskReport,
    ReturnMetrics,
    RiskAdjustedMetrics,
    RiskMetrics,
    RiskScore,
    RiskLevel,
)


def report(fund_id):
    return FundRiskReport(
        run_id="run",
        fund_id=fund_id,
        name=fund_id,
        category="cat",
        instrument_type="etf",
        market="US",
        benchmark_label="Same Index",
        analysis_currency="INR",
        native_currency="USD",
        generated_at=datetime.now(UTC),
        data_quality=DataQuality(
            observation_count=500,
            return_observation_count=499,
            first_observation=datetime.now(UTC),
            last_observation=datetime.now(UTC),
            history_years=2,
            stale_days=0,
            sufficient_for_core_metrics=True,
            sufficient_for_three_year_metrics=False,
            score=0.8,
        ),
        returns=ReturnMetrics(),
        risk=RiskMetrics(),
        risk_adjusted=RiskAdjustedMetrics(),
        risk_score=RiskScore(
            score=30,
            level=RiskLevel.MODERATE,
            risk_class="broad_equity",
            structural_floor=18,
            structural_addition=2,
            quality_score=60,
            components=[],
            explanation="test",
        ),
    )


def test_same_benchmark_and_correlation_are_reported():
    index = pd.date_range("2020-01-01", periods=500, freq="B", tz="UTC")
    base = pd.Series(np.random.default_rng(42).normal(0, 0.01, 500), index=index)
    result = build_comparisons(
        "run",
        [report("a"), report("b")],
        {"a": base, "b": base * 0.99},
    )
    assert result.same_benchmark_groups
    assert result.correlations[0].correlation > 0.99
