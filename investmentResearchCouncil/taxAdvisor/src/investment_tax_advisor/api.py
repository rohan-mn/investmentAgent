from __future__ import annotations

import shutil
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import __version__
from .calculator import TaxCalculator
from .hermes_orchestration import HermesTaxAdvisor, HermesTaxAdvisorError
from .opportunities import TaxOpportunityEngine
from .rules import InstrumentTaxProfileRegistry, RulePackLoader
from .schemas import (
    PlanningOpportunity,
    StrategyPreferences,
    TaxAdviceRequest,
    TaxAgentAdvice,
    TaxCalculationRequest,
    TaxCalculationResult,
    TaxCategory,
)
from .settings import settings


class AdviceFromInputsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tax_input: TaxCalculationRequest
    user_instructions: str | None = Field(default=None, max_length=4000)
    # Backwards compatibility for the v0.2.1 frontend payload.
    user_goal: str | None = Field(default=None, max_length=4000)
    strategy_preferences: StrategyPreferences = Field(default_factory=StrategyPreferences)

    @model_validator(mode="after")
    def resolve_instruction_alias(self) -> "AdviceFromInputsRequest":
        if self.user_instructions and self.user_goal and self.user_instructions != self.user_goal:
            raise ValueError("Send either user_instructions or user_goal, not conflicting values.")
        return self

    @property
    def resolved_user_instructions(self) -> str | None:
        return self.user_instructions or self.user_goal


class DeterministicAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: TaxCalculationResult
    opportunities: list[PlanningOpportunity]


class AdviceEnvelope(DeterministicAnalysis):
    advice: TaxAgentAdvice


rules = RulePackLoader().load()
registry = InstrumentTaxProfileRegistry()
calculator = TaxCalculator(rules=rules, instrument_registry=registry)
opportunity_engine = TaxOpportunityEngine(calculator=calculator)
hermes_agent = HermesTaxAdvisor()

app = FastAPI(
    title="investmentAgent Tax Advisor",
    version=__version__,
    description=(
        "Deterministic Indian new-regime tax planning engine with a schema-constrained "
        "Hermes explanation agent."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service_version": __version__,
        "evidence_transport": "ascii-v2",
        "loaded_from": __file__,
        "rule_pack_id": rules.rule_pack_id,
        "hermes_profile": settings.hermes_profile,
        "hermes_binary_found": shutil.which(settings.hermes_binary) is not None,
    }


@app.get("/api/v1/tax/rules")
def get_rules() -> dict[str, Any]:
    return rules.raw


@app.get("/api/v1/tax/instrument-profiles")
def get_instrument_profiles() -> dict[str, Any]:
    return registry.public_view()


@app.get("/api/v1/tax/catalog")
def get_tax_catalog() -> dict[str, Any]:
    return {
        "tax_year": rules.tax_year,
        "tax_categories": [item.value for item in TaxCategory],
        "holding_periods": {
            "equity_111a_112a": {"long_term_after_days": 365, "stt_required": True},
            "foreign_equity": {"long_term_after_days": 730, "stt_required": False},
            "specified_mutual_fund_slab": {"always_short_term": True},
        },
        "foreign_reporting": {
            "resident_schedules": ["FA", "FSI", "TR"],
            "foreign_tax_credit_form": "Form 67",
            "amounts_expected_in": "INR",
        },
    }


@app.post("/api/v1/tax/calculate", response_model=TaxCalculationResult)
def calculate_tax(payload: TaxCalculationRequest) -> TaxCalculationResult:
    try:
        return calculator.calculate(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/tax/analyse", response_model=DeterministicAnalysis)
def analyse_tax(payload: TaxCalculationRequest) -> DeterministicAnalysis:
    try:
        result = calculator.calculate(payload)
        opportunities = opportunity_engine.generate(payload, result)
        return DeterministicAnalysis(calculation=result, opportunities=opportunities)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/tax/analyse-strategies", response_model=DeterministicAnalysis)
def analyse_tax_strategies(payload: AdviceFromInputsRequest) -> DeterministicAnalysis:
    try:
        result = calculator.calculate(payload.tax_input)
        opportunities = opportunity_engine.generate(
            payload.tax_input,
            result,
            user_instructions=payload.resolved_user_instructions,
            strategy_preferences=payload.strategy_preferences,
        )
        return DeterministicAnalysis(calculation=result, opportunities=opportunities)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/tax/advise", response_model=AdviceEnvelope)
def advise_tax(payload: AdviceFromInputsRequest) -> AdviceEnvelope:
    try:
        result = calculator.calculate(payload.tax_input)
        opportunities = opportunity_engine.generate(
            payload.tax_input,
            result,
            user_instructions=payload.resolved_user_instructions,
            strategy_preferences=payload.strategy_preferences,
        )
        advice = hermes_agent.advise(
            TaxAdviceRequest(
                calculation=result,
                opportunities=opportunities,
                user_instructions=payload.resolved_user_instructions,
                strategy_preferences=payload.strategy_preferences,
            )
        )
        return AdviceEnvelope(
            calculation=result,
            opportunities=opportunities,
            advice=advice,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HermesTaxAdvisorError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def run() -> None:
    uvicorn.run(
        "investment_tax_advisor.api:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )
