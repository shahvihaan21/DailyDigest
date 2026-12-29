import pytest

from backend.app.services.security import (
    UnsafeURLError,
    make_word_excerpt,
    sanitize_html_to_text,
    validate_outbound_url,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "ftp://example.com/feed.xml",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://localhost:8000/api/health",
        "http://127.0.0.1/feed.xml",
        "http://10.0.0.5/internal.rss",
        "http://172.16.0.1/feed.xml",
        "http://192.168.1.10/feed.xml",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/feed.xml",
        "https://printer.local/rss",
    ],
)
def test_validate_outbound_url_blocks_unsafe_destinations(bad_url):
    with pytest.raises(UnsafeURLError):
        validate_outbound_url(bad_url, resolve_dns=False)


def test_validate_outbound_url_allows_public_ip_literal():
    assert validate_outbound_url("https://8.8.8.8/feed.xml", resolve_dns=False) == "https://8.8.8.8/feed.xml"


def test_sanitize_html_to_text_removes_scripts_and_tags():
    raw = '<p>Hello <b>World</b> &amp; AI</p><script>alert("xss")</script><img src="x" />'
    assert sanitize_html_to_text(raw) == "Hello World & AI"
    assert sanitize_html_to_text("   ") is None
    assert sanitize_html_to_text(None) is None


def test_make_word_excerpt_truncates_to_15_words():
    text = "One two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen"
    excerpt = make_word_excerpt(text, max_words=15)
    assert excerpt is not None
    words = excerpt.rstrip(".").split()
    assert len(words) == 15
    assert make_word_excerpt(None) is None
