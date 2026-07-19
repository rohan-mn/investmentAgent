from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class RiskLevel(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"
    EXTREME = "extreme"
    INSUFFICIENT_DATA = "insufficient_data"


class DataQuality(BaseModel):
    observation_count: int
    return_observation_count: int
    first_observation: datetime | None
    last_observation: datetime | None
    history_years: float | None
    stale_days: int | None
    sufficient_for_core_metrics: bool
    sufficient_for_three_year_metrics: bool
    score: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)


class RollingStats(BaseModel):
    window: str
    observations: int
    minimum: float | None = None
    median: float | None = None
    maximum: float | None = None
    positive_ratio: float | None = None


class ReturnMetrics(BaseModel):
    total_return: float | None = None
    cagr: float | None = None
    trailing_returns: dict[str, float | None] = Field(default_factory=dict)
    annualized_return_arithmetic: float | None = None
    best_daily_return: float | None = None
    worst_daily_return: float | None = None
    best_month_return: float | None = None
    worst_month_return: float | None = None
    positive_daily_ratio: float | None = None
    positive_month_ratio: float | None = None
    rolling_returns: list[RollingStats] = Field(default_factory=list)


class RiskMetrics(BaseModel):
    annualized_volatility: float | None = None
    downside_deviation: float | None = None
    max_drawdown: float | None = None
    current_drawdown: float | None = None
    max_drawdown_duration_days: int | None = None
    current_drawdown_duration_days: int | None = None
    historical_var_95: float | None = None
    historical_cvar_95: float | None = None
    historical_var_99: float | None = None
    historical_cvar_99: float | None = None
    skewness: float | None = None
    excess_kurtosis: float | None = None
    ulcer_index: float | None = None


class RiskAdjustedMetrics(BaseModel):
    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    calmar_ratio: float | None = None


class BenchmarkMetrics(BaseModel):
    benchmark_fund_id: str
    proxy_quality: str
    proxy_reason: str
    aligned_observations: int
    correlation: float | None = None
    beta: float | None = None
    alpha_annualized: float | None = None
    r_squared: float | None = None
    tracking_error: float | None = None
    information_ratio: float | None = None
    upside_capture_ratio: float | None = None
    downside_capture_ratio: float | None = None


class ScoreComponent(BaseModel):
    name: str
    raw_value: float | None
    normalized_risk: float = Field(ge=0.0, le=100.0)
    weight: float = Field(ge=0.0, le=1.0)
    weighted_points: float = Field(ge=0.0)


class RiskScore(BaseModel):
    score: float = Field(ge=0.0, le=100.0)
    level: RiskLevel
    risk_class: str
    structural_floor: float
    structural_addition: float
    quality_score: float = Field(ge=0.0, le=100.0)
    components: list[ScoreComponent]
    flags: list[str] = Field(default_factory=list)
    unmeasured_risks: list[str] = Field(default_factory=list)
    explanation: str


class FundRiskReport(BaseModel):
    run_id: str
    fund_id: str
    name: str
    category: str
    instrument_type: str
    market: str
    benchmark_label: str | None
    source_id: str | None = None
    description: str | None = None
    registry_metadata: dict[str, Any] = Field(default_factory=dict)
    analysis_currency: str
    native_currency: str
    generated_at: datetime
    data_quality: DataQuality
    returns: ReturnMetrics
    risk: RiskMetrics
    risk_adjusted: RiskAdjustedMetrics
    benchmark_metrics: BenchmarkMetrics | None = None
    risk_score: RiskScore
    warnings: list[str] = Field(default_factory=list)
    native_currency_metrics: dict[str, Any] | None = None


class CorrelationPair(BaseModel):
    fund_a: str
    fund_b: str
    observations: int
    correlation: float
    strength: str


class DuplicateGroup(BaseModel):
    fund_ids: list[str]
    reason: str
    benchmark: str | None = None
    minimum_pair_correlation: float | None = None


class CategoryRanking(BaseModel):
    category: str
    by_lowest_risk: list[str]
    by_quality_score: list[str]


class ComparisonReport(BaseModel):
    run_id: str
    generated_at: datetime
    correlations: list[CorrelationPair]
    same_benchmark_groups: list[DuplicateGroup]
    likely_duplicate_groups: list[DuplicateGroup]
    category_rankings: list[CategoryRanking]
    warnings: list[str] = Field(default_factory=list)


class RiskRunSummary(BaseModel):
    run_id: str
    started_at: datetime
    finished_at: datetime
    requested_fund_ids: list[str] | None
    funds_discovered: int
    reports_created: int
    reports_failed: int
    comparison_created: bool
    errors: dict[str, str] = Field(default_factory=dict)
