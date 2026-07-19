import json
from pathlib import Path

from investment_risk_advisor.advisor.context_builder import compact_fund_context
from investment_risk_advisor.advisor.knowledge import PrincipleLibrary


def test_context_forbids_allocations():
    library = PrincipleLibrary(Path("knowledge/principles.json"))
    report = {
        "fund_id": "qqq",
        "name": "QQQ",
        "category": "direct_us_etf",
        "instrument_type": "etf",
        "market": "US",
        "benchmark_label": "Nasdaq-100",
        "analysis_currency": "INR",
        "data_quality": {"history_years": 5},
        "returns": {},
        "risk": {},
        "risk_adjusted": {},
        "benchmark_metrics": None,
        "risk_score": {
            "risk_class": "concentrated_international_equity",
            "flags": ["concentration_risk"],
        },
        "warnings": [],
    }
    context = compact_fund_context(report, None, library)
    assert context["scope"]["portfolio_available"] is False
    assert "allocation" in context["scope"]["prohibited_output"]
    assert context["principles"]
