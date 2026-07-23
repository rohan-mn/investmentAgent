from __future__ import annotations

import json
from decimal import Decimal

import pytest

from investment_tax_advisor.hermes_orchestration import (
    HermesExecution,
    HermesTaxAdvisor,
    HermesTaxAdvisorError,
)
from investment_tax_advisor.schemas import (
    PlanningOpportunity,
    TaxAdviceRequest,
)


def build_request(request_factory):
    from investment_tax_advisor.calculator import TaxCalculator

    calculation = TaxCalculator().calculate(request_factory(gross_salary="1275000"))
    opportunity = PlanningOpportunity(
        opportunity_id="opp-test",
        opportunity_type="loss_carry_forward",
        title="Test",
        action="Test action",
        calculations=["Baseline tax = INR 0."],
        assumptions=[],
        caveats=[],
        rule_ids=["TEST"],
    )
    return TaxAdviceRequest(calculation=calculation, opportunities=[opportunity])


def valid_output(calculation_id: str, opportunity_id: str = "opp-test") -> dict:
    return {
        "calculation_id": calculation_id,
        "summary": "The deterministic calculation reports no tax due.",
        "recommendations": [
            {
                "opportunity_id": opportunity_id,
                "priority": "low",
                "action": "Test action",
                "rationale": "This follows the supplied deterministic opportunity.",
                "mathematical_evidence": ["Baseline tax = INR 0."],
                "caveats": [],
            }
        ],
        "warnings": [],
        "professional_review_topics": [],
        "disclaimer": "This is a planning estimate, not tax or legal advice.",
    }


def test_agent_accepts_schema_valid_known_opportunity(monkeypatch, request_factory):
    request = build_request(request_factory)
    output = valid_output(request.calculation.calculation_id)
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

    advice = agent.advise(request)
    assert advice.recommendations[0].opportunity_id == "opp-test"


def test_agent_rejects_unknown_opportunity_id(monkeypatch, request_factory):
    request = build_request(request_factory)
    output = valid_output(request.calculation.calculation_id, opportunity_id="invented")
    agent = HermesTaxAdvisor()
    monkeypatch.setattr(
        agent,
        "_run",
        lambda prompt: HermesExecution(
            profile="tax-savings-advisor",
            stdout=f"```json\n{json.dumps(output)}\n```",
            stderr="",
            return_code=0,
        ),
    )

    with pytest.raises(HermesTaxAdvisorError, match="not produced"):
        agent.advise(request)


def test_agent_rejects_mismatched_calculation_id(monkeypatch, request_factory):
    request = build_request(request_factory)
    output = valid_output("tax-wrong")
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

    with pytest.raises(HermesTaxAdvisorError, match="calculation_id"):
        agent.advise(request)


def test_agent_rejects_invented_mathematical_evidence(monkeypatch, request_factory):
    request = build_request(request_factory)
    output = valid_output(request.calculation.calculation_id)
    output["recommendations"][0]["mathematical_evidence"] = ["Invented saving = INR 999."]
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

    with pytest.raises(HermesTaxAdvisorError, match="mathematical evidence"):
        agent.advise(request)


def test_agent_rejects_invented_numeric_claim(monkeypatch, request_factory):
    request = build_request(request_factory)
    output = valid_output(request.calculation.calculation_id)
    output["summary"] = "This saves INR 999 even though the engine did not say so."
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

    with pytest.raises(HermesTaxAdvisorError, match="numeric claims"):
        agent.advise(request)


def test_agent_repairs_mojibake_and_returns_exact_deterministic_evidence(
    monkeypatch, request_factory
):
    from investment_tax_advisor.calculator import TaxCalculator

    calculation = TaxCalculator().calculate(request_factory(gross_salary="1275000"))
    exact = "Eligible cap = 14% × INR 560002.00 = INR 78400.28."
    request = TaxAdviceRequest(
        calculation=calculation,
        opportunities=[
            PlanningOpportunity(
                opportunity_id="opp-test-encoding",
                opportunity_type="employer_nps_section_124",
                title="Encoding test",
                action="Test action",
                calculations=[exact],
                assumptions=[],
                caveats=[],
                rule_ids=["TEST"],
            )
        ],
    )
    output = valid_output(calculation.calculation_id, "opp-test-encoding")
    output["recommendations"][0]["mathematical_evidence"] = [
        "Eligible cap = 14% Ã— INR 560002.00 = INR 78400.28."
    ]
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

    advice = agent.advise(request)

    assert advice.recommendations[0].mathematical_evidence == [exact]


def test_hermes_output_bytes_are_decoded_as_utf8_before_platform_locale():
    raw = "Eligible cap = 14% × INR 560002.00".encode("utf-8")

    assert HermesTaxAdvisor._decode_process_output(raw) == (
        "Eligible cap = 14% × INR 560002.00"
    )


def test_agent_accepts_ascii_engine_evidence_when_hermes_returns_mojibake(
    monkeypatch, request_factory
):
    from investment_tax_advisor.calculator import TaxCalculator

    calculation = TaxCalculator().calculate(request_factory(gross_salary="1275000"))
    exact = "Eligible cap = 14% x INR 560002.00 = INR 78400.28."
    request = TaxAdviceRequest(
        calculation=calculation,
        opportunities=[
            PlanningOpportunity(
                opportunity_id="opp-test-ascii-encoding",
                opportunity_type="employer_nps_section_124",
                title="Encoding test",
                action="Test action",
                calculations=[exact],
                assumptions=[],
                caveats=[],
                rule_ids=["TEST"],
            )
        ],
    )
    output = valid_output(calculation.calculation_id, "opp-test-ascii-encoding")
    output["recommendations"][0]["mathematical_evidence"] = [
        "Eligible cap = 14% Ã— INR 560002.00 = INR 78400.28."
    ]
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

    advice = agent.advise(request)
    assert advice.recommendations[0].mathematical_evidence == [exact]


def test_canonical_evidence_repairs_double_mojibake():
    damaged = "Eligible cap = 14% ÃƒÂ— INR 560002.00 = INR 78400.28."
    expected = "Eligible cap = 14% x INR 560002.00 = INR 78400.28."

    assert HermesTaxAdvisor._canonical_evidence_text(damaged) == expected


def test_agent_uses_authoritative_disclaimer_and_synthesises_plan(
    monkeypatch, request_factory
):
    from investment_tax_advisor.schemas import AUTHORITATIVE_ADVISOR_DISCLAIMER

    request = build_request(request_factory)
    output = valid_output(request.calculation.calculation_id)
    output["disclaimer"] = "Educational output only."
    # Simulate an older Hermes profile that does not yet emit plan fields.
    output.pop("instruction_response", None)
    output.pop("instruction_conflicts", None)
    output.pop("plan", None)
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

    advice = agent.advise(request)

    assert advice.disclaimer == AUTHORITATIVE_ADVISOR_DISCLAIMER
    assert advice.instruction_response
    assert len(advice.plan) == 1
    assert advice.plan[0].opportunity_id == "opp-test"
