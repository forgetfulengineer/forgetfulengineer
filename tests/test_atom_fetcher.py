# ruff: noqa: E501
from datetime import datetime
from pathlib import Path

import feedparser
import httpx
import pytest

from github_profile.fetchers.atom import (
    FeedParseError,
    ParsedAtomEntry,
    fetch_atom_entries,
    resolve_cover_url,
)

MINIMAL_ATOM_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Test Post</title>
    <link href="https://forgetfulengineer.github.io/test-post/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
</feed>
"""


def _mock_client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


# spectra-scenario: fetch-latest-articles / Return canonical path map without checking cover images
def test_fetch_atom_entries_returns_canonical_map_without_cover_checks() -> None:
    """Verify feed is fetched once with zero cover checks and keyed by canonical path."""
    entries = "".join(
        f'<entry><title>Post {index}</title><link href="https://forgetfulengineer.github.io/Topic/Post-{index}/"/><published>2026-11-{23 - index:02}T11:00:00Z</published></entry>'
        for index in range(6)
    )
    xml = (
        f'<feed xmlns="http://www.w3.org/2005/Atom"><title>Feed</title>{entries}</feed>'
    )
    requests: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, str(request.url)))
        return httpx.Response(200, text=xml)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = fetch_atom_entries(client=client)

    assert requests == [("GET", "https://forgetfulengineer.github.io/atom.xml")]
    assert len(result) == 6
    assert set(result) == {f"/Topic/Post-{index}/" for index in range(6)}
    assert isinstance(result["/Topic/Post-0/"], ParsedAtomEntry)
    assert result["/Topic/Post-0/"].published_at == datetime(2026, 11, 23, 11, 0, 0)


# spectra-scenario: fetch-latest-articles / Select newest metadata for duplicate canonical paths
# spectra-scenario: fetch-latest-articles / Select newest metadata for duplicate canonical paths / Canonical deduplication and precision cases
@pytest.mark.parametrize(
    (
        "path_1",
        "pub_1",
        "path_2",
        "pub_2",
        "expected_keys",
        "expected_title",
        "expected_published_at",
        "expected_categories",
        "expected_tags",
    ),
    [
        (
            "/AI/%E4%B8%AD%E6%96%87/",
            "2026-11-23T11:04:22.200Z",
            "/AI/中文/",
            "2026-11-23T11:04:22.800Z",
            {"/AI/中文/"},
            "Entry 2",
            datetime(2026, 11, 23, 11, 4, 22, 800000),
            ["Cat2"],
            ["tag2"],
        ),
        (
            "/AI/Post-One/",
            "2026-11-25T12:30:00Z",
            "/AI/Post-One/",
            "2026-11-25T12:30:00Z",
            {"/AI/Post-One/"},
            "Entry 1",
            datetime(2026, 11, 25, 12, 30, 0),
            ["Cat1"],
            ["tag1"],
        ),
        (
            "/AI/Post-One/",
            "2026-11-25T12:30:00Z",
            "/ai/post-one/",
            "2026-11-26T12:30:00Z",
            {"/AI/Post-One/", "/ai/post-one/"},
            "Entry 1",
            datetime(2026, 11, 25, 12, 30, 0),
            ["Cat1"],
            ["tag1"],
        ),
    ],
)
def test_fetch_atom_entries_canonical_deduplication_and_precision(
    path_1: str,
    pub_1: str,
    path_2: str,
    pub_2: str,
    expected_keys: set[str],
    expected_title: str,
    expected_published_at: datetime,
    expected_categories: list[str],
    expected_tags: list[str],
) -> None:
    """Verify canonical deduplication keeps newest published_at and preserves first on tie."""
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Duplicate Feed</title>
  <entry>
    <title>Entry 1</title>
    <link href="https://forgetfulengineer.github.io{path_1}"/>
    <published>{pub_1}</published>
    <category term="Cat1" scheme="https://forgetfulengineer.github.io/categories/Cat1/"/>
    <category term="tag1" scheme="https://forgetfulengineer.github.io/tags/tag1/"/>
  </entry>
  <entry>
    <title>Entry 2</title>
    <link href="https://forgetfulengineer.github.io{path_2}"/>
    <published>{pub_2}</published>
    <category term="Cat2" scheme="https://forgetfulengineer.github.io/categories/Cat2/"/>
    <category term="tag2" scheme="https://forgetfulengineer.github.io/tags/tag2/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert set(result) == expected_keys
    if len(expected_keys) == 1:
        only_entry = next(iter(result.values()))
        assert only_entry.title == expected_title
        assert only_entry.published_at == expected_published_at
        assert only_entry.categories == expected_categories
        assert only_entry.tags == expected_tags
    else:
        assert result["/AI/Post-One/"].title == "Entry 1"
        assert result["/AI/Post-One/"].published_at == datetime(2026, 11, 25, 12, 30, 0)
        assert result["/AI/Post-One/"].categories == ["Cat1"]
        assert result["/AI/Post-One/"].tags == ["tag1"]
        assert result["/ai/post-one/"].title == "Entry 2"
        assert result["/ai/post-one/"].published_at == datetime(2026, 11, 26, 12, 30, 0)
        assert result["/ai/post-one/"].categories == ["Cat2"]
        assert result["/ai/post-one/"].tags == ["tag2"]


# spectra-scenario: fetch-latest-articles / Preserve sub-second precision and fallback to published_parsed
def test_fetch_atom_entries_preserves_subsecond_and_rfc2822_fallback() -> None:
    """Verify ISO-8601 fractional seconds are preserved and RFC 2822 falls back to published_parsed."""
    atom_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Sub-second Precision Feed</title>
  <entry>
    <title>Subsecond Post</title>
    <link href="https://forgetfulengineer.github.io/posts/later/"/>
    <published>2026-11-23T11:04:22.900Z</published>
  </entry>
</feed>
"""
    rss_xml = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>RFC 2822 Feed</title>
    <item>
      <title>RFC 2822 Post</title>
      <link>https://forgetfulengineer.github.io/posts/rfc2822/</link>
      <pubDate>Mon, 23 Nov 2026 11:04:22 GMT</pubDate>
    </item>
  </channel>
</rss>
"""
    with _mock_client(
        httpx.MockTransport(lambda request: httpx.Response(200, text=atom_xml))
    ) as client:
        atom_result = fetch_atom_entries(client=client)

    with _mock_client(
        httpx.MockTransport(lambda request: httpx.Response(200, text=rss_xml))
    ) as client:
        rss_result = fetch_atom_entries(client=client)

    assert atom_result["/posts/later/"].published_at == datetime(
        2026, 11, 23, 11, 4, 22, 900000
    )
    assert rss_result["/posts/rfc2822/"].title == "RFC 2822 Post"
    assert rss_result["/posts/rfc2822/"].published_at == datetime(
        2026, 11, 23, 11, 4, 22
    )


# spectra-scenario: fetch-latest-articles / Skip entry whose URL path cannot be normalized
def test_fetch_atom_entries_skips_non_normalizable_path(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify root-only entry path logs a warning and is skipped without failing valid entries."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Root Path Feed</title>
  <entry>
    <title>Root Entry</title>
    <link href="https://forgetfulengineer.github.io/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
  <entry>
    <title>Valid Entry</title>
    <link href="https://forgetfulengineer.github.io/valid-post/"/>
    <published>2026-11-24T11:04:22.000Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with caplog.at_level("WARNING"):
        with _mock_client(transport) as client:
            result = fetch_atom_entries(client=client)

    assert list(result) == ["/valid-post/"]
    assert any(
        "non-normalizable" in record.message.lower() for record in caplog.records
    )


def test_fetch_atom_entries_matches_double_encoded_path() -> None:
    """Verify double-encoded path segments remain intact as canonical map keys."""
    xml = MINIMAL_ATOM_XML.replace("/test-post/", "/Topic/100%2520done/")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert list(result) == ["/Topic/100%2520done/"]
    assert result["/Topic/100%2520done/"].title == "Test Post"


# spectra-scenario: fetch-latest-articles / Reject invalid Atom fetch timeout before request
@pytest.mark.parametrize(
    "timeout",
    [float("nan"), float("inf"), float("-inf"), 0.0, -1.0],
)
def test_fetch_atom_entries_rejects_invalid_timeout_before_request(
    timeout: float,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=MINIMAL_ATOM_XML)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="timeout must be a positive finite value"):
            fetch_atom_entries(client=client, timeout=timeout)

    assert requests == []


# spectra-scenario: fetch-latest-articles / Successful HTTP 200 fetch and parse
def test_fetch_atom_entries_http_200_success() -> None:
    """Verify HTTP 200 Atom XML is fetched, parsed, and returned as ParsedAtomEntry dict."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=MINIMAL_ATOM_XML)
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert list(result) == ["/test-post/"]
    entry = result["/test-post/"]
    assert isinstance(entry, ParsedAtomEntry)
    assert entry.title == "Test Post"
    assert str(entry.url) == "https://forgetfulengineer.github.io/test-post/"


# spectra-scenario: fetch-latest-articles / HTTP error response
@pytest.mark.parametrize("status_code", [404, 500])
def test_fetch_atom_entries_http_error_raises(status_code: int) -> None:
    """Verify non-2xx HTTP status raises HTTPStatusError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status_code, text="error")
    )
    with _mock_client(transport) as client:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / Request timeout or connection failure
@pytest.mark.parametrize(
    "exc_factory",
    [
        lambda req: httpx.ReadTimeout("timed out", request=req),
        lambda req: httpx.ConnectError("connection failed", request=req),
    ],
)
def test_fetch_atom_entries_transport_errors_propagate(exc_factory) -> None:
    """Verify timeout and connection failures propagate explicitly."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_factory(request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.RequestError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / Malformed or non-feed XML payload
@pytest.mark.parametrize(
    "payload", ["not xml at all <<<", "<html><body>Hi</body></html>"]
)
def test_fetch_atom_entries_malformed_feed_raises(payload: str) -> None:
    """Verify malformed XML or non-feed payloads raise FeedParseError."""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=payload))
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / Malformed or non-feed XML payload
def test_fetch_atom_entries_plain_text_not_treated_as_path_or_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-'<' plain text is passed as bytes and raises FeedParseError without external I/O."""
    original_parse = feedparser.parse
    seen_inputs: list[object] = []

    def spy_parse(url_file_stream_or_string, *args, **kwargs):
        seen_inputs.append(url_file_stream_or_string)
        return original_parse(url_file_stream_or_string, *args, **kwargs)

    monkeypatch.setattr(feedparser, "parse", spy_parse)

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200, content=b"https://example.com/should-not-fetch"
        )
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_atom_entries(client=client)

    assert len(seen_inputs) == 1
    assert isinstance(seen_inputs[0], bytes)


# spectra-scenario: fetch-latest-articles / Extract categories and tags from Atom schemes
# spectra-scenario: fetch-latest-articles / Extract categories and tags from Atom schemes / Scheme-based classification
def test_fetch_atom_entries_classifies_categories_and_tags_by_scheme() -> None:
    """Verify categories and tags are separated strictly by category.scheme path."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>PHP Runtime</title>
    <link href="https://forgetfulengineer.github.io/Backend/PHP/php-runtime-sapi/"/>
    <published>2026-11-23T11:04:22.000Z</published>
    <category term="Backend" scheme="https://forgetfulengineer.github.io/categories/Backend/"/>
    <category term="PHP" scheme="https://forgetfulengineer.github.io/categories/Backend/PHP/"/>
    <category term="php" scheme="https://forgetfulengineer.github.io/tags/php/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    entry = result["/Backend/PHP/php-runtime-sapi/"]
    assert entry.categories == ["Backend", "PHP"]
    assert entry.tags == ["php"]


# spectra-scenario: fetch-latest-articles / Ignore category with missing or unexpected scheme
def test_fetch_atom_entries_ignores_unexpected_or_missing_scheme() -> None:
    """Verify categories with missing or unrecognized scheme are ignored."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Scheme Test</title>
    <link href="https://forgetfulengineer.github.io/scheme-test/"/>
    <published>2026-11-23T11:04:22.000Z</published>
    <category term="Featured" scheme="https://example.com/topics/featured/"/>
    <category term="Uncategorized"/>
    <category term="AI" scheme="https://forgetfulengineer.github.io/categories/AI/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert result["/scheme-test/"].categories == ["AI"]
    assert result["/scheme-test/"].tags == []


# spectra-scenario: fetch-latest-articles / Deduplicate repeated terms within categories or tags
def test_fetch_atom_entries_deduplicates_category_and_tag_terms() -> None:
    """Verify duplicate terms within categories or tags preserve first-seen order."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Dedup Test</title>
    <link href="https://forgetfulengineer.github.io/dedup-test/"/>
    <published>2026-11-23T11:04:22.000Z</published>
    <category term="Backend" scheme="https://forgetfulengineer.github.io/categories/Backend/"/>
    <category term="Backend" scheme="https://forgetfulengineer.github.io/categories/Backend/"/>
    <category term="php" scheme="https://forgetfulengineer.github.io/tags/php/"/>
    <category term="ai" scheme="https://forgetfulengineer.github.io/tags/ai/"/>
    <category term="php" scheme="https://forgetfulengineer.github.io/tags/php/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert result["/dedup-test/"].categories == ["Backend"]
    assert result["/dedup-test/"].tags == ["php", "ai"]


# spectra-scenario: fetch-latest-articles / Ignore category with malformed scheme URI
def test_fetch_atom_entries_ignores_malformed_scheme_uri(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify malformed category scheme URI logs warning and is ignored without failing feed."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Malformed Scheme Feed</title>
  <entry>
    <title>Resilient Entry</title>
    <link href="https://forgetfulengineer.github.io/posts/resilient/"/>
    <published>2026-11-23T11:04:22.000Z</published>
    <category term="Broken" scheme="http://[::1"/>
    <category term="AI" scheme="https://forgetfulengineer.github.io/categories/AI/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with caplog.at_level("WARNING"):
        with _mock_client(transport) as client:
            result = fetch_atom_entries(client=client)

    assert result["/posts/resilient/"].categories == ["AI"]
    assert result["/posts/resilient/"].tags == []
    assert any("scheme" in record.message.lower() for record in caplog.records)


# spectra-scenario: fetch-latest-articles / Missing or unparseable published timestamp
def test_fetch_atom_entries_excludes_missing_or_unparseable_published() -> None:
    """Verify entries without valid published are excluded even if updated exists."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>No Published</title>
    <link href="https://forgetfulengineer.github.io/no-pub/"/>
    <updated>2026-11-25T10:00:00Z</updated>
  </entry>
  <entry>
    <title>Bad Published</title>
    <link href="https://forgetfulengineer.github.io/bad-pub/"/>
    <published>not-a-date</published>
    <updated>2026-11-25T10:00:00Z</updated>
  </entry>
  <entry>
    <title>Valid Post</title>
    <link href="https://forgetfulengineer.github.io/valid-pub/"/>
    <published>2026-11-20T10:00:00Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert list(result) == ["/valid-pub/"]


def test_fetch_atom_entries_from_representative_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify end-to-end Atom parsing using the representative fixture without cover requests."""
    fixture_path = Path(__file__).parent / "fixtures" / "atom_sample.xml"
    fixture_xml = fixture_path.read_text(encoding="utf-8")
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, text=fixture_xml)

    transport = httpx.MockTransport(handler)
    original_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )

    result = fetch_atom_entries()

    assert requested_urls == ["https://forgetfulengineer.github.io/atom.xml"]
    assert len(result) >= 5
    php_entry = result["/Backend/PHP/php-runtime-sapi/"]
    assert php_entry.title == "【PHP】執行環境與 SAPI"
    assert php_entry.categories == ["Backend", "PHP"]
    assert php_entry.tags == ["php", "sapi"]


# spectra-scenario: fetch-latest-articles / Cover image loads successfully via HEAD
def test_resolve_cover_url_succeeds_via_head() -> None:
    """Verify candidate .webp cover URL is kept when HEAD returns 200."""
    article_url = "https://forgetfulengineer.github.io/Backend/Linux/Understanding-Data-Redirection/"
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD" and str(request.url) == expected_cover:
            return httpx.Response(200)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        assert resolve_cover_url(article_url, client=client) == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image HEAD returns 405 and GET succeeds
def test_resolve_cover_url_head_405_falls_back_to_get() -> None:
    """Verify 405 on HEAD falls back to GET to confirm cover availability."""
    article_url = "https://forgetfulengineer.github.io/test-post/"
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == expected_cover:
            if request.method == "HEAD":
                return httpx.Response(405)
            if request.method == "GET":
                return httpx.Response(200)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        assert resolve_cover_url(article_url, client=client) == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image returns 404 without unnecessary retries
def test_resolve_cover_url_404_falls_back_without_retrying() -> None:
    """Verify 404 cover falls back to og_image.png immediately without 3 retries."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        cover_attempts += 1
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/test-post/", client=client
        )

    assert cover_attempts == 1
    assert result == "https://forgetfulengineer.github.io/img/og_image.png"


# spectra-scenario: fetch-latest-articles / Cover image retries transient errors up to 3 times
def test_resolve_cover_url_retries_transient_errors_and_succeeds() -> None:
    """Verify transient cover errors retry up to 3 total attempts and succeed."""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        cover_attempts += 1
        if cover_attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/test-post/", client=client
        )

    assert cover_attempts == 3
    assert result == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image falls back after 3 failed attempts
def test_resolve_cover_url_falls_back_after_3_failed_attempts() -> None:
    """Verify cover falls back to og_image.png after 3 failed transient attempts."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        cover_attempts += 1
        raise httpx.ReadTimeout("timeout", request=request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/test-post/", client=client
        )

    assert cover_attempts == 3
    assert result == "https://forgetfulengineer.github.io/img/og_image.png"


# spectra-scenario: fetch-latest-articles / Unfollowed 3xx cover response retries and falls back
def test_resolve_cover_url_unfollowed_3xx_retries_and_falls_back() -> None:
    """Verify 3xx without Location retries up to 3 attempts and falls back to og_image.png."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        cover_attempts += 1
        return httpx.Response(302)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/test-post/", client=client
        )

    assert cover_attempts == 3
    assert result == "https://forgetfulengineer.github.io/img/og_image.png"


# spectra-scenario: fetch-latest-articles / Unfollowed 3xx cover response recovers on retry
def test_resolve_cover_url_unfollowed_3xx_recovers_on_retry() -> None:
    """Verify 3xx without Location retries and keeps candidate cover when retry returns 200."""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        cover_attempts += 1
        if cover_attempts == 1:
            return httpx.Response(302)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/test-post/", client=client
        )

    assert cover_attempts == 2
    assert result == expected_cover


def test_resolve_cover_url_empty_slug_falls_back_without_request() -> None:
    """Verify empty slug URL immediately returns fallback cover without HTTP requests."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url(
            "https://forgetfulengineer.github.io/", client=client
        )

    assert requests == []
    assert result == "https://forgetfulengineer.github.io/img/og_image.png"


# spectra-scenario: fetch-latest-articles / Follow an HTTP redirect to the Atom feed
def test_fetch_atom_entries_follows_http_redirects() -> None:
    """Verify 3xx redirect responses are followed to fetch and parse the target Atom feed."""
    redirect_target = "https://cdn.forgetfulengineer.github.io/atom.xml"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(301, headers={"Location": redirect_target})
        if str(request.url) == redirect_target:
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = fetch_atom_entries(client=client)

    assert list(result) == ["/test-post/"]
    assert result["/test-post/"].title == "Test Post"


# spectra-scenario: fetch-latest-articles / Non-UTF-8 XML decoded via XML declaration
def test_fetch_atom_entries_decodes_non_utf8_xml_declaration() -> None:
    """Verify raw bytes without HTTP charset header decode via XML encoding declaration."""
    xml_bytes = (
        '<?xml version="1.0" encoding="iso-8859-1"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<title>Test Feed</title>"
        "<entry>"
        "<title>Caf\xe9 Notes</title>"
        '<link href="https://forgetfulengineer.github.io/cafe-notes/"/>'
        "<published>2026-11-23T11:04:22.000Z</published>"
        "</entry>"
        "</feed>"
    ).encode("iso-8859-1")

    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=xml_bytes)
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert result["/cafe-notes/"].title == "Café Notes"


# spectra-scenario: fetch-latest-articles / UTF-8 feed without Content-Type header or XML declaration
def test_fetch_atom_entries_decodes_utf8_without_content_type_or_xml_declaration() -> (
    None
):
    """Verify UTF-8 Chinese feed without Content-Type or XML declaration decodes as UTF-8."""
    xml_bytes = (
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<title>技術筆記</title>"
        "<entry>"
        "<title>深入理解 Python 非同步編程</title>"
        '<link href="https://forgetfulengineer.github.io/python-async/"/>'
        "<published>2026-11-23T11:04:22.000Z</published>"
        '<category term="後端開發" scheme="https://forgetfulengineer.github.io/categories/後端開發/"/>'
        '<category term="非同步" scheme="https://forgetfulengineer.github.io/tags/非同步/"/>'
        "</entry>"
        "</feed>"
    ).encode()

    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=xml_bytes)
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    entry = result["/python-async/"]
    assert entry.title == "深入理解 Python 非同步編程"
    assert entry.categories == ["後端開發"]
    assert entry.tags == ["非同步"]


# spectra-scenario: fetch-latest-articles / UTF-8 feed without Content-Type header or XML declaration
def test_fetch_atom_entries_decodes_utf8_with_blank_content_type_header() -> None:
    """Verify whitespace-only Content-Type falls back to application/xml and decodes UTF-8."""
    xml_bytes = (
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<title>技術筆記</title>"
        "<entry>"
        "<title>中文測試標題</title>"
        '<link href="/posts/zh-test/"/>'
        "<published>2026-11-23T11:04:22.000Z</published>"
        '<category term="系統架構" scheme="https://forgetfulengineer.github.io/categories/系統架構/"/>'
        '<category term="測試" scheme="https://forgetfulengineer.github.io/tags/測試/"/>'
        "</entry>"
        "</feed>"
    ).encode()

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content=xml_bytes,
            headers={"Content-Type": "   "},
        )
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    entry = result["/posts/zh-test/"]
    assert entry.title == "中文測試標題"
    assert str(entry.url) == "https://forgetfulengineer.github.io/posts/zh-test/"
    assert entry.categories == ["系統架構"]
    assert entry.tags == ["測試"]


# spectra-scenario: fetch-latest-articles / Relative entry link resolved against final response URL
def test_fetch_atom_entries_resolves_relative_link_against_response_url() -> None:
    """Verify relative entry link without xml:base resolves against final response URL."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Relative Post</title>
    <link href="/posts/hello/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert (
        str(result["/posts/hello/"].url)
        == "https://forgetfulengineer.github.io/posts/hello/"
    )


# spectra-scenario: fetch-latest-articles / Relative entry link resolved against final response URL
def test_fetch_atom_entries_whitespace_content_location_falls_back_to_response_url() -> (
    None
):
    """Verify whitespace-only Content-Location falls back to the final response URL."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Whitespace Content-Location Post</title>
    <link href="/posts/hello/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            text=xml,
            headers={"Content-Location": "   \t  "},
        )
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert (
        str(result["/posts/hello/"].url)
        == "https://forgetfulengineer.github.io/posts/hello/"
    )


# spectra-scenario: fetch-latest-articles / Relative entry link resolved against Content-Location header
# spectra-scenario: fetch-latest-articles / Relative entry link resolved against Content-Location header / Relative and absolute Content-Location base resolution
@pytest.mark.parametrize(
    ("feed_url", "content_location", "entry_href", "expected_url"),
    [
        (
            "https://forgetfulengineer.github.io/feeds/atom.xml",
            "/blog/atom.xml",
            "posts/hello/",
            "https://forgetfulengineer.github.io/blog/posts/hello/",
        ),
        (
            "https://forgetfulengineer.github.io/feeds/atom.xml",
            "https://cdn.example.com/blog/atom.xml",
            "posts/hello/",
            "https://cdn.example.com/blog/posts/hello/",
        ),
    ],
)
def test_fetch_atom_entries_resolves_relative_link_against_content_location(
    feed_url: str,
    content_location: str,
    entry_href: str,
    expected_url: str,
) -> None:
    """Verify non-whitespace Content-Location takes precedence over final response URL."""
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Content-Location Post</title>
    <link href="{entry_href}"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            text=xml,
            headers={"Content-Location": content_location},
        )
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(feed_url=feed_url, client=client)

    only_entry = next(iter(result.values()))
    assert str(only_entry.url) == expected_url


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with partial entries is rejected
def test_fetch_atom_entries_bozo_with_only_invalid_entries_raises() -> None:
    """Verify bozo feed yielding only invalid entries raises FeedParseError instead of {}."""
    broken_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Broken Entry Missing Published And Unclosed</title>
    <link href="not-a-valid-url"/>
  </entry>
"""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=broken_xml)
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with partial entries is rejected
def test_fetch_atom_entries_bozo_with_partial_entries_raises() -> None:
    """Verify bozo feed with valid partial entries raises FeedParseError."""
    partial_bozo_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Truncated Feed</title>
  <entry>
    <title>Valid Entry Before Truncation</title>
    <link href="https://forgetfulengineer.github.io/Topic/Valid-Post/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
"""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=partial_bozo_xml)
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with partial entries is rejected
def test_fetch_atom_entries_versionless_feed_with_entries_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify versionless parsed feed with entries raises FeedParseError."""
    fake_parsed = feedparser.FeedParserDict(
        bozo=False,
        version="",
        entries=[
            feedparser.FeedParserDict(
                title="Entry Without Feed Version",
                link="https://forgetfulengineer.github.io/Topic/Valid-Post/",
                published="2026-11-23T11:04:22.000Z",
            )
        ],
    )
    monkeypatch.setattr(feedparser, "parse", lambda *args, **kwargs: fake_parsed)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=MINIMAL_ATOM_XML)
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_atom_entries(client=client)


# spectra-scenario: fetch-latest-articles / NonXMLContentType feed with valid version continues parsing
def test_fetch_atom_entries_non_xml_content_type_with_version_succeeds() -> None:
    """Verify NonXMLContentType feed with valid version continues parsing."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            text=MINIMAL_ATOM_XML,
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
    )
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert result["/test-post/"].title == "Test Post"


# spectra-scenario: fetch-latest-articles / Valid empty Atom feed returns empty dict
def test_fetch_atom_entries_valid_empty_feed_returns_empty_dict() -> None:
    """Verify well-formed Atom feed with zero entries returns {}."""
    empty_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Empty Feed</title>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=empty_xml))
    with _mock_client(transport) as client:
        result = fetch_atom_entries(client=client)

    assert result == {}


# spectra-scenario: fetch-latest-articles / Feed parse error redacts URL secrets and malformed URLs
@pytest.mark.parametrize(
    ("feed_url", "expected_present", "unexpected_parts", "use_stub_client"),
    [
        (
            "https://user:secret@example.com:8443/atom.xml?token=abc#frag",
            "https://example.com:8443/atom.xml",
            ("user", "secret", "token=abc", "frag"),
            False,
        ),
        (
            "https://user:secret@example.com:bad/atom.xml?token=abc",
            "<redacted URL>",
            ("user", "secret", "example.com:bad", "token=abc"),
            True,
        ),
    ],
)
def test_fetch_atom_entries_parse_error_redacts_url_secrets(
    feed_url: str,
    expected_present: str,
    unexpected_parts: tuple[str, ...],
    use_stub_client: bool,
) -> None:
    """Verify FeedParseError redacts URL secrets and malformed URLs."""
    if use_stub_client:

        class _StubClient:
            def get(self, url: str, *, follow_redirects: bool = True) -> httpx.Response:
                return httpx.Response(
                    200,
                    text="not xml at all <<<",
                    request=httpx.Request("GET", "https://example.com/atom.xml"),
                )

        with pytest.raises(FeedParseError) as exc_info:
            fetch_atom_entries(feed_url=feed_url, client=_StubClient())  # type: ignore[arg-type]
    else:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, text="not xml at all <<<")
        )
        with _mock_client(transport) as client:
            with pytest.raises(FeedParseError) as exc_info:
                fetch_atom_entries(feed_url=feed_url, client=client)

    message = str(exc_info.value)
    assert expected_present in message
    for secret in unexpected_parts:
        assert secret not in message


# spectra-scenario: fetch-latest-articles / Warning logs redact entry URL secrets and ValidationError input values
# spectra-scenario: fetch-latest-articles / Warning logs redact entry URL secrets and ValidationError input values / Warning log redaction cases
@pytest.mark.parametrize(
    ("entry_link", "published_tag", "expected_present"),
    [
        (
            "https://user:secret@example.com/?token=abc#frag",
            "<published>2026-11-23T11:04:22.000Z</published>",
            "https://example.com/",
        ),
        (
            "https://user:secret@example.com/post/?token=abc#frag",
            "<published>not-a-date</published>",
            "https://example.com/post/",
        ),
        (
            "https://user:secret@example.com:bad/post/?token=abc#frag",
            "<published>2026-11-23T11:04:22.000Z</published>",
            "<redacted URL>",
        ),
    ],
)
def test_fetch_atom_entries_warning_logs_redact_entry_url_secrets(
    caplog: pytest.LogCaptureFixture,
    entry_link: str,
    published_tag: str,
    expected_present: str,
) -> None:
    """Verify warning logs redact userinfo, query, fragment, and ValidationError input values."""
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Sensitive URL Feed</title>
  <entry>
    <title>Sensitive Entry</title>
    <link href="{entry_link}"/>
    {published_tag}
  </entry>
  <entry>
    <title>Valid Entry</title>
    <link href="https://forgetfulengineer.github.io/valid-post/"/>
    <published>2026-11-24T11:04:22.000Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with caplog.at_level("WARNING"):
        with _mock_client(transport) as client:
            result = fetch_atom_entries(client=client)

    assert list(result) == ["/valid-post/"]
    assert caplog.records
    combined = "\n".join(record.getMessage() for record in caplog.records)
    assert expected_present in combined
    for secret in ("user", "secret", "token=abc", "frag"):
        assert secret not in combined


# spectra-scenario: fetch-latest-articles / Warning logs redact entry URL secrets and ValidationError input values
def test_fetch_atom_entries_warning_log_preserves_missing_link(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify missing entry link stays distinguishable instead of becoming '<redacted URL>'."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Missing Link Feed</title>
  <entry>
    <title>Missing Link Entry</title>
    <published>not-a-date</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with caplog.at_level("WARNING"):
        with _mock_client(transport) as client:
            result = fetch_atom_entries(client=client)

    assert result == {}
    assert caplog.records
    combined = "\n".join(record.getMessage() for record in caplog.records)
    assert "<redacted URL>" not in combined
    assert "None" in combined


# spectra-scenario: fetch-latest-articles / Malformed article URL falls back without HTTP request
def test_resolve_cover_url_malformed_url_falls_back_without_request() -> None:
    """Verify malformed URL returning ValueError from urlparse falls back without HTTP requests."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        result = resolve_cover_url("http://[::1", client=client)

    assert requests == []
    assert result == "https://forgetfulengineer.github.io/img/og_image.png"
