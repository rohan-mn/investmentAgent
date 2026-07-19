from datetime import UTC, datetime

from investment_risk_advisor.risk_engine.schemas import (
    DataQuality,
    ReturnMetrics,
    RiskAdjustedMetrics,
    RiskMetrics,
)
from investment_risk_advisor.risk_engine.scoring import calculate_risk_score


def quality():
    return DataQuality(
        observation_count=1000,
        return_observation_count=999,
        first_observation=datetime(2020, 1, 1, tzinfo=UTC),
        last_observation=datetime(2025, 1, 1, tzinfo=UTC),
        history_years=5,
        stale_days=1,
        sufficient_for_core_metrics=True,
        sufficient_for_three_year_metrics=True,
        score=1,
    )


def policy():
    import json
    from pathlib import Path
    return json.loads(Path("config/risk_policy.json").read_text())


def test_crypto_structural_floor_is_high():
    score = calculate_risk_score(
        {"id": "ibit", "category": "direct_us_etf", "instrument_type": "etf", "benchmark": "Bitcoin"},
        quality(),
        ReturnMetrics(positive_month_ratio=0.55),
        RiskMetrics(
            annualized_volatility=0.20,
            downside_deviation=0.15,
            max_drawdown=-0.25,
            historical_cvar_95=-0.04,
            ulcer_index=0.10,
            skewness=-0.5,
            excess_kurtosis=1,
        ),
        RiskAdjustedMetrics(sharpe_ratio=0.5, sortino_ratio=0.8, calmar_ratio=0.4),
        policy(),
    )
    assert score.score >= 65
    assert score.risk_class == "crypto"


def test_liquid_debt_has_unmeasured_credit_risk():
    score = calculate_risk_score(
        {"id": "hdfc-liquid", "category": "liquid_debt", "instrument_type": "mutual_fund", "benchmark": "Nifty Liquid Index"},
        quality(),
        ReturnMetrics(positive_month_ratio=0.9),
        RiskMetrics(
            annualized_volatility=0.01,
            downside_deviation=0.005,
            max_drawdown=-0.005,
            historical_cvar_95=-0.001,
            ulcer_index=0.002,
            skewness=0,
            excess_kurtosis=0,
        ),
        RiskAdjustedMetrics(sharpe_ratio=1, sortino_ratio=2, calmar_ratio=2),
        policy(),
    )
    assert score.score >= 10
    assert "portfolio_credit_quality" in score.unmeasured_risks
