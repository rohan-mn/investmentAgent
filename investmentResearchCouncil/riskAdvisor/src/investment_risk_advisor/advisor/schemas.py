from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class AdviceDecision(StrEnum):
    PREFER = 'prefer'
    CONSIDER = 'consider'
    HOLD_OFF = 'hold_off'
    AVOID_UNTIL_CLARIFIED = 'avoid_until_clarified'


class Conviction(StrEnum):
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'


class MetricEvidence(BaseModel):
    fund_id: str
    metric: str
    value: str
    interpretation: str


class SimpleScenario(BaseModel):
    investor_situation: str
    goal: str
    time_horizon: str
    example_amount: str
    how_the_advice_applies: str
    what_could_go_wrong: str


class AlternativeConsidered(BaseModel):
    fund_id: str
    why_not_preferred: str


class FundRecommendation(BaseModel):
    recommendation_id: str
    fund_ids: list[str] = Field(min_length=1, max_length=3)
    decision: AdviceDecision
    portfolio_role: str
    conviction: Conviction
    advice: str
    why_this_choice: list[str] = Field(min_length=2, max_length=5)
    evidence: list[MetricEvidence] = Field(min_length=2, max_length=6)
    tradeoffs: list[str] = Field(min_length=1, max_length=5)
    alternatives_considered: list[AlternativeConsidered] = Field(
        default_factory=list,
        max_length=4,
    )
    simple_scenario: SimpleScenario
    conditions_that_would_change_advice: list[str] = Field(
        default_factory=list,
        max_length=5,
    )


class DeferredFund(BaseModel):
    fund_id: str
    reason: str
    fact_needed_before_reconsidering: str


class RegistryAdvice(BaseModel):
    decision_summary: str
    recommendations: list[FundRecommendation] = Field(min_length=2, max_length=5)
    defer_or_avoid: list[DeferredFund] = Field(default_factory=list, max_length=8)
    redundancy_actions: list[str] = Field(default_factory=list, max_length=8)
    important_missing_facts: list[str] = Field(default_factory=list, max_length=10)
    principles_applied: list[str] = Field(default_factory=list, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=8)
    not_personalized: bool = True
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode='after')
    def unique_recommendation_ids(self):
        ids = [item.recommendation_id for item in self.recommendations]
        if len(ids) != len(set(ids)):
            raise ValueError('recommendation_id values must be unique')
        return self
