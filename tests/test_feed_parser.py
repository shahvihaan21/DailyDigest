from backend.app.services.feed_parser import parse_feed_bytes


RSS2_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test Daily</title>
    <link>https://example.com/</link>
    <item>
      <title>Markets Rally on Strong Earnings</title>
      <link>https://example.com/articles/1?utm_source=rss</link>
      <guid>guid-101</guid>
      <pubDate>Mon, 28 Dec 2026 10:00:00 GMT</pubDate>
      <description><![CDATA[<p>Global equities advanced today following strong quarterly guidance across banking and industrial technology leaders worldwide.</p>]]></description>
    </item>
    <item>
      <title></title>
      <link>https://example.com/articles/missing-title</link>
    </item>
    <item>
      <title>Headline Only Item Without Date or Description</title>
      <link>https://example.com/articles/2</link>
    </item>
  </channel>
</rss>
"""

ATOM_SAMPLE = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom Science</title>
  <entry>
    <title>Exoplanet Atmosphere Mapped</title>
    <link href="https://science.example.org/exoplanet" rel="alternate" />
    <id>urn:uuid:1225c695-cfb8-4ebb-aaaa-80da344efa6a</id>
    <updated>2026-12-28T08:30:00Z</updated>
    <summary>Researchers detected carbon-bearing molecules in a distant temperate exoplanet atmosphere using infrared spectroscopy.</summary>
  </entry>
</feed>
"""

RDF_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">
  <channel rdf:about="https://rdf.example.org/">
    <title>RDF Policy Feed</title>
    <link>https://rdf.example.org/</link>
  </channel>
  <item rdf:about="https://rdf.example.org/policy-1">
    <title>New Energy Grid Standard Published</title>
    <link>https://rdf.example.org/policy-1</link>
    <description>Updated interoperability guidelines for regional power networks.</description>
  </item>
</rdf:RDF>
"""


def test_parse_rss2_handles_missing_dates_and_descriptions():
    res = parse_feed_bytes(RSS2_SAMPLE, base_url="https://example.com/")
    assert res.valid is True
    assert res.feed_format == "rss"
    # Item with missing title must be skipped
    assert len(res.entries) == 2

    first = res.entries[0]
    assert first.title == "Markets Rally on Strong Earnings"
    assert first.canonical_url == "https://example.com/articles/1"
    assert first.guid == "guid-101"
    assert first.published_at is not None
    assert first.description is not None
    assert len(first.excerpt.rstrip(".").split()) == 15

    second = res.entries[1]
    assert second.title == "Headline Only Item Without Date or Description"
    assert second.description is None
    assert second.excerpt is None
    assert second.published_at is None


def test_parse_atom_feed():
    res = parse_feed_bytes(ATOM_SAMPLE)
    assert res.valid is True
    assert res.feed_format == "atom"
    assert len(res.entries) == 1
    assert res.entries[0].title == "Exoplanet Atmosphere Mapped"
    assert res.entries[0].original_url == "https://science.example.org/exoplanet"
    assert res.entries[0].published_at is not None


def test_parse_rss1_rdf_feed():
    res = parse_feed_bytes(RDF_SAMPLE)
    assert res.valid is True
    assert res.feed_format == "rss"
    assert len(res.entries) == 1
    assert res.entries[0].title == "New Energy Grid Standard Published"


def test_parse_invalid_xml_and_empty_body():
    bad = parse_feed_bytes(b"<html><body>Not an RSS feed</body></html>")
    assert bad.valid is False
    assert bad.error is not None

    broken = parse_feed_bytes(b"<rss><channel><item><title>Broken")
    assert broken.valid is False

    empty = parse_feed_bytes(b"   ")
    assert empty.valid is False
