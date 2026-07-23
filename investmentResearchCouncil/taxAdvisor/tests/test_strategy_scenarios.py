from __future__ import annotations

import json
from decimal import Decimal

from investment_tax_advisor.calculator import TaxCalculator
from investment_tax_advisor.hermes_orchestration import HermesExecution, HermesTaxAdvisor
from investment_tax_advisor.opportunities import TaxOpportunityEngine
from investment_tax_advisor.schemas import (
    RiskLevel,
    StrategyPreferences,
    TaxAdviceRequest,
)


def test_unconventional_debt_instruction_creates_risk_labelled_property_scenarios(request_factory):
    request = request_factory(gross_salary="1505870", basic_salary="560001.99")
    calculator = TaxCalculator()
    result = calculator.calculate(request)

    opportunities = TaxOpportunityEngine(calculator).generate(
        request,
        result,
        user_instructions=(
            "Give me both tax-saving advice and plans. Any unconventional methods like "
            "taking on debt are allowed. Compare India, Dubai and Singapore property."
        ),
        strategy_preferences=StrategyPreferences(broad_advice=True),
    )

    property_items = [
        item for item in opportunities if item.opportunity_type == "leveraged_property_scenario"
    ]
    assert len(property_items) == 3
    assert all(item.risk_level == RiskLevel.HIGH_RISK for item in property_items)
    assert all(any("Monthly EMI" in line for line in item.calculations) for item in property_items)
    assert all(any("Modelled current-year tax reduction" in line for line in item.calculations) for item in property_items)
    india = next(item for item in property_items if item.opportunity_id.endswith("-in"))
    assert india.current_year_tax_delta == Decimal("0.00")
    assert india.default_stance == "avoid"


def test_explicit_avoid_debt_suppresses_property_scenarios(request_factory):
    request = request_factory(gross_salary="1505870", basic_salary="560001.99")
    calculator = TaxCalculator()
    result = calculator.calculate(request)

    opportunities = TaxOpportunityEngine(calculator).generate(
        request,
        result,
        user_instructions="Give broad unconventional advice but avoid debt and home loans.",
        strategy_preferences=StrategyPreferences(broad_advice=True),
    )

    assert not any(item.opportunity_type == "leveraged_property_scenario" for item in opportunities)


def test_fund_request_creates_zero_deduction_guardrail(request_factory):
    request = request_factory(gross_salary="1505870")
    calculator = TaxCalculator()
    result = calculator.calculate(request)

    opportunities = TaxOpportunityEngine(calculator).generate(
        request,
        result,
        user_instructions="Suggest tax-saving ETF funds and an investment plan.",
    )

    guardrail = next(
        item for item in opportunities if item.opportunity_id == "opp-new-regime-fund-deduction-guardrail"
    )
    assert guardrail.risk_level == RiskLevel.NO_RISK
    assert guardrail.current_year_tax_delta == Decimal("0")
    assert any("deduction" in line.lower() and "INR 0" in line for line in guardrail.calculations)


def test_hermes_fallback_does_not_silently_drop_requested_property_card(monkeypatch, request_factory):
    request = request_factory(gross_salary="1505870", basic_salary="560001.99")
    calculator = TaxCalculator()
    result = calculator.calculate(request)
    opportunities = TaxOpportunityEngine(calculator).generate(
        request,
        result,
        user_instructions="Unconventional debt-backed property plans are allowed.",
    )
    nps = next(item for item in opportunities if item.opportunity_id == "opp-employer-nps-section-124")
    advice_request = TaxAdviceRequest(
        calculation=result,
        opportunities=opportunities,
        user_instructions="Unconventional debt-backed property plans are allowed.",
    )
    output = {
        "calculation_id": result.calculation_id,
        "instruction_response": "I prioritised the supplied opportunities.",
        "instruction_conflicts": [],
        "summary": "The supplied deterministic scenarios were reviewed.",
        "recommendations": [
            {
                "opportunity_id": nps.opportunity_id,
                "priority": "high",
                "stance": "execute",
                "action": nps.action,
                "rationale": "This is the lowest-complexity supplied tax-reduction action.",
                "mathematical_evidence": [nps.calculations[0]],
                "caveats": nps.caveats,
            }
        ],
        "plan": [],
        "warnings": [],
        "professional_review_topics": [],
        "disclaimer": "planning",
    }
    agent = HermesTaxAdvisor()
    monkeypatch.setattr(
        agent,
        "_run",
        lambda prompt: HermesExecution(
            profile="tax-savings-advisor",
            stdout=json.dumps(output),
            stderr="",
            return_code=0,
        ),
    )

    advice = agent.advise(advice_request)

    property_ids = {
        item.opportunity_id
        for item in opportunities
        if item.opportunity_type == "leveraged_property_scenario"
    }
    returned_ids = {item.opportunity_id for item in advice.recommendations}
    assert property_ids
    assert property_ids.issubset(returned_ids)
    assert any(item.stance in {"avoid", "review", "consider"} for item in advice.recommendations if item.opportunity_id in property_ids)
