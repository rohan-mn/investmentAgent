from investment_risk_advisor.debate.normalization import (
    normalize_debate_report,
)


def advisor_payload():
    scenario = {
        "investor_situation": "Hypothetical investor",
        "goal": "Long-term growth",
        "time_horizon": "10 years",
        "example_amount": "₹10,000",
        "how_the_advice_applies": "Use a limited satellite position.",
        "what_could_go_wrong": "A severe drawdown occurs.",
    }

    def recommendation(recommendation_id, fund_id):
        return {
            "recommendation_id": recommendation_id,
            "fund_ids": [fund_id],
            "decision": "consider",
            "portfolio_role": "satellite",
            "conviction": "medium",
            "advice": f"Consider {fund_id} conditionally.",
            "why_this_choice": ["Reason one", "Reason two"],
            "evidence": [
                {
                    "fund_id": fund_id,
                    "metric": "risk_score",
                    "value": "70",
                    "interpretation": "High risk",
                },
                {
                    "fund_id": fund_id,
                    "metric": "max_drawdown",
                    "value": "-40%",
                    "interpretation": "Large historical loss",
                },
            ],
            "tradeoffs": ["High volatility"],
            "alternatives_considered": [],
            "simple_scenario": scenario,
            "conditions_that_would_change_advice": [],
        }

    return {
        "decision_summary": "Conditional satellite ideas.",
        "recommendations": [
            recommendation("ibit", "ibit"),
            recommendation("smh", "smh"),
        ],
        "defer_or_avoid": [],
        "redundancy_actions": [],
        "important_missing_facts": [],
        "principles_applied": [],
        "limitations": [],
        "not_personalized": True,
    }


def challenge(recommendation_id, fund_id):
    return {
        "recommendation_id": recommendation_id,
        "fund_ids": [fund_id],
        "verdict": "partially_supported",
        "what_the_advisor_got_right": ["Risk was acknowledged."],
        "counterarguments": ["The scenario may understate losses."],
        "overlooked_alternatives": [],
        "scenario_failure_case": "The investor sells during a drawdown.",
        "evidence_or_fact_needed": [],
        "revised_advice": "Keep the advice conditional.",
    }


def test_extra_challenges_are_discarded_without_rerun():
    raw = {
        "overall_verdict": "Some recommendations are conditional.",
        "recommendation_challenges": [
            challenge("fbtc", "fbtc"),
            challenge("smh", "smh"),
            challenge("hdfc-silver-etf", "hdfc-silver-etf"),
            challenge("ibit", "ibit"),
            challenge(
                "motilal-nifty-smallcap-250",
                "motilal-nifty-smallcap-250",
            ),
        ],
        "strongest_bull_case": "Potential upside.",
        "strongest_bear_case": "Large drawdowns.",
        "cross_cutting_biases": [],
        "unresolved_questions": [],
        "confidence": 0.6,
        "limitations": [],
        "not_personalized": True,
    }

    normalized, notes = normalize_debate_report(
        raw,
        advisor_payload(),
    )

    assert [
        item.recommendation_id
        for item in normalized.recommendation_challenges
    ] == ["ibit", "smh"]
    assert any("Discarded unsolicited" in note for note in notes)


def test_missing_advisor_challenge_remains_error():
    raw = {
        "overall_verdict": "Incomplete.",
        "recommendation_challenges": [
            challenge("ibit", "ibit"),
            challenge("fbtc", "fbtc"),
        ],
        "strongest_bull_case": "Potential upside.",
        "strongest_bear_case": "Large drawdowns.",
        "cross_cutting_biases": [],
        "unresolved_questions": [],
        "confidence": 0.5,
        "limitations": [],
        "not_personalized": True,
    }

    try:
        normalize_debate_report(raw, advisor_payload())
    except ValueError as exc:
        assert "Missing Advisor recommendation IDs" in str(exc)
    else:
        raise AssertionError("Expected an incomplete-review error")
