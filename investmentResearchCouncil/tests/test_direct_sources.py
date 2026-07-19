from pathlib import Path

from investment_research_council.news_finder.discovery import (
    _contains_topic,
)
from investment_research_council.news_finder.sources import (
    TrustedSources,
)


def test_direct_source_configuration_loads() -> None:
    config = Path("config/trusted_sources.json")
    sources = TrustedSources.load(config)

    assert any(
        feed.name == "SEBI Official RSS"
        for feed in sources.rss_feeds
    )
    assert any(
        page.name == "Nifty Indices Press Releases"
        for page in sources.listing_pages
    )
    assert sources.tier_for_url(
        "https://www.sebi.gov.in/sebirss.xml"
    ) == 1


def test_topic_matching_is_case_insensitive() -> None:
    assert _contains_topic(
        "RBI announces a MONETARY POLICY decision",
        ("monetary policy",),
        (),
    )
