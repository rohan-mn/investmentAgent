from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class ChallengeVerdict(StrEnum):
    SUPPORTED = 'supported'
    PARTIALLY_SUPPORTED = 'partially_supported'
    CHALLENGED = 'challenged'
    INSUFFICIENT_EVIDENCE = 'insufficient_evidence'


class RecommendationChallenge(BaseModel):
    recommendation_id: str
    fund_ids: list[str] = Field(min_length=1, max_length=3)
    verdict: ChallengeVerdict
    what_the_advisor_got_right: list[str] = Field(default_factory=list, max_length=4)
    counterarguments: list[str] = Field(min_length=1, max_length=5)
    overlooked_alternatives: list[str] = Field(default_factory=list, max_length=4)
    scenario_failure_case: str
    evidence_or_fact_needed: list[str] = Field(default_factory=list, max_length=5)
    revised_advice: str


class DebateReport(BaseModel):
    overall_verdict: str
    recommendation_challenges: list[RecommendationChallenge] = Field(
        min_length=2,
        max_length=5,
    )
    strongest_bull_case: str
    strongest_bear_case: str
    cross_cutting_biases: list[str] = Field(default_factory=list, max_length=8)
    unresolved_questions: list[str] = Field(default_factory=list, max_length=10)
    confidence: float = Field(ge=0.0, le=1.0)
    limitations: list[str] = Field(default_factory=list, max_length=8)
    not_personalized: bool = True
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
