from investment_research_council.news_finder.extractor import (
    ArticleExtractor,
)


def test_beautifulsoup_fallback_extracts_article() -> None:
    title = "RBI Announces Monetary Policy Decision"

    html = f"""
    <html>
      <body>
        <nav>
          Home About Publications Notifications
        </nav>

        <main>
          <h1>{title}</h1>

          <p>
            The Reserve Bank of India announced its monetary
            policy decision following the meeting of the
            Monetary Policy Committee.
          </p>

          <p>
            The decision discusses interest rates, liquidity,
            inflation, financial stability and broader economic
            conditions affecting financial markets.
          </p>

          <p>
            This paragraph provides enough additional official
            release content to make the document suitable for
            source-grounded analysis by the News Finder.
          </p>

          <p>
            The release also explains the considerations behind
            the decision and the conditions that may affect future
            policy actions and market liquidity.
          </p>

          <p>
            Investors should distinguish the official policy
            announcement from forecasts or commentary made by
            third-party publishers.
          </p>
        </main>

        <footer>
          Copyright and navigation links.
        </footer>
      </body>
    </html>
    """

    text = (
        ArticleExtractor
        ._extract_with_beautifulsoup(
            html=html,
            title=title,
        )
    )

    assert title in text
    assert "market liquidity" in text
    assert "Copyright and navigation links" not in text