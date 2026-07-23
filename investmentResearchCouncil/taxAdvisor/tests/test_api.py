from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from investment_tax_advisor.api import app


def test_health_and_analyse_endpoints():
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["rule_pack_id"] == "IN-TY-2026-27-NEW-REGIME-v1"

    sample_path = Path(__file__).resolve().parents[1] / "examples/sample_request.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    response = client.post("/api/v1/tax/analyse", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["calculation"]["calculation_id"].startswith("tax-")
    assert any(
        item["opportunity_id"] == "opp-employer-nps-section-124"
        for item in body["opportunities"]
    )


def test_tax_catalog_exposes_foreign_equity_contract():
    client = TestClient(app)
    response = client.get("/api/v1/tax/catalog")
    assert response.status_code == 200
    body = response.json()
    assert "foreign_equity" in body["tax_categories"]
    assert body["holding_periods"]["foreign_equity"]["long_term_after_days"] == 730
    assert body["foreign_reporting"]["foreign_tax_credit_form"] == "Form 67"


def test_advice_request_accepts_new_user_instructions_field():
    from investment_tax_advisor.api import AdviceFromInputsRequest

    sample_path = Path(__file__).resolve().parents[1] / "examples/sample_request.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    parsed = AdviceFromInputsRequest.model_validate(
        {"tax_input": payload, "user_instructions": "Prioritise liquidity."}
    )
    assert parsed.resolved_user_instructions == "Prioritise liquidity."


def test_advice_request_keeps_user_goal_backwards_compatibility():
    from investment_tax_advisor.api import AdviceFromInputsRequest

    sample_path = Path(__file__).resolve().parents[1] / "examples/sample_request.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    parsed = AdviceFromInputsRequest.model_validate(
        {"tax_input": payload, "user_goal": "Avoid leverage."}
    )
    assert parsed.resolved_user_instructions == "Avoid leverage."
