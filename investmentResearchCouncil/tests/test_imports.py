def test_news_pipeline_imports() -> None:
    from investment_research_council.news_finder.discovery import (
        GdeltDiscovery,
        RssDiscovery,
        merge_candidates,
    )
    from investment_research_council.news_finder.pipeline import (
        NewsFinderPipeline,
    )

    assert GdeltDiscovery is not None
    assert RssDiscovery is not None
    assert merge_candidates is not None
    assert NewsFinderPipeline is not None