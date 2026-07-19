import feedparser


def test_feedparser_parses_raw_feed_bytes() -> None:
    raw_feed = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Test Feed</title>
        <item>
          <title>Monetary Policy Update</title>
          <link>https://example.com/update</link>
          <description>Repo rate and liquidity update.</description>
        </item>
      </channel>
    </rss>
    """

    parsed = feedparser.parse(raw_feed)

    assert len(parsed.entries) == 1
    assert parsed.entries[0].title == "Monetary Policy Update"