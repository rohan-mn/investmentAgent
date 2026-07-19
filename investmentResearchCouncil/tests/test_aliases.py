from investment_research_council.news_finder.aliases import (
    build_search_plans,
    match_funds_by_text,
)
from investment_research_council.news_finder.schemas import Fund


def fund(**updates):
    payload = {
        "id": "qqq",
        "name": "Invesco QQQ",
        "category": "direct_us_etf",
        "instrument_type": "etf",
        "market": "US",
        "native_currency": "USD",
        "provider": "yahoo",
        "source_id": "QQQ",
        "benchmark": "Nasdaq-100",
    }
    payload.update(updates)
    return Fund(**payload)


def test_search_plans_include_name_ticker_and_benchmark():
    plans = build_search_plans([fund()], {})
    queries = {plan.query for plan in plans}
    assert '"Invesco QQQ"' in queries
    assert '"QQQ" ETF fund' in queries
    assert any("Nasdaq-100" in query for query in queries)


def test_alias_match_is_case_insensitive():
    index = {"qqq": ["Invesco QQQ", "QQQ ETF"]}
    assert match_funds_by_text("NEWS ABOUT qqq etf", index) == ["qqq"]
