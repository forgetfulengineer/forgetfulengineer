# ruff: noqa: E501
import httpx
import pytest

from github_profile.fetchers.atom import (
    FeedParseError,
    fetch_articles_by_paths,
    fetch_latest_articles,
)
from github_profile.models.article import Article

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


# spectra-scenario: fetch-popular-articles / Match double-encoded paths in Atom
def test_fetch_articles_by_paths_matches_double_encoded_path() -> None:
    xml = MINIMAL_ATOM_XML.replace("/test-post/", "/Topic/100%2520done/")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=xml if request.url.path == "/atom.xml" else "")

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_articles_by_paths(["/Topic/100%2520done/"], client=client)

    assert [article.title for article in articles] == ["Test Post"]
    assert str(articles[0].url).endswith("/Topic/100%2520done/")


# spectra-scenario: fetch-popular-articles / Reuse metadata from anywhere in the complete Atom Feed
def test_fetch_articles_by_paths_scans_full_feed_and_checks_only_matching_cover() -> (
    None
):
    entries = "".join(
        f'<entry><title>Post {index}</title><link href="https://forgetfulengineer.github.io/Topic/Post-{index}/"/><published>2026-11-{23 - index:02}T11:00:00Z</published></entry>'
        for index in range(6)
    )
    xml = (
        f'<feed xmlns="http://www.w3.org/2005/Atom"><title>Feed</title>{entries}</feed>'
    )
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return (
            httpx.Response(200, text=xml)
            if request.url.path == "/atom.xml"
            else httpx.Response(200)
        )

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_articles_by_paths(["/Topic/Post-5/"], client=client)

    assert [article.title for article in articles] == ["Post 5"]
    assert requests == [
        "https://forgetfulengineer.github.io/atom.xml",
        "https://forgetfulengineer.github.io/gallery/covers/Post-5.webp",
    ]


# spectra-scenario: fetch-popular-articles / Reject non-finite or non-positive timeout before Atom request
@pytest.mark.parametrize(
    "timeout",
    [float("nan"), float("inf"), float("-inf"), 0.0, -1.0],
)
def test_fetch_articles_by_paths_rejects_invalid_timeout_before_request(
    timeout: float,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=MINIMAL_ATOM_XML)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="timeout must be a positive finite value"):
            fetch_articles_by_paths(["/test-post/"], client=client, timeout=timeout)

    assert requests == []


# spectra-scenario: fetch-latest-articles / Reject invalid latest Atom timeout before request
@pytest.mark.parametrize(
    "timeout",
    [float("nan"), float("inf"), float("-inf"), 0.0, -1.0],
)
def test_fetch_latest_articles_rejects_invalid_timeout_before_request(
    timeout: float,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=MINIMAL_ATOM_XML)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="timeout must be a positive finite value"):
            fetch_latest_articles(client=client, timeout=timeout)

    assert requests == []


# spectra-scenario: fetch-latest-articles / Successful HTTP 200 fetch and parse
def test_fetch_latest_articles_http_200_success() -> None:
    """Verify HTTP 200 Atom XML is fetched, parsed, and returned as Article list."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=MINIMAL_ATOM_XML)
    )
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert isinstance(articles[0], Article)
    assert articles[0].title == "Test Post"
    assert str(articles[0].url) == "https://forgetfulengineer.github.io/test-post/"


# spectra-scenario: fetch-latest-articles / HTTP error response
@pytest.mark.parametrize("status_code", [404, 500])
def test_fetch_latest_articles_http_error_raises(status_code: int) -> None:
    """Verify non-2xx HTTP status raises HTTPStatusError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status_code, text="error")
    )
    with _mock_client(transport) as client:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / Request timeout or connection failure
@pytest.mark.parametrize(
    "exc_factory",
    [
        lambda req: httpx.ReadTimeout("timed out", request=req),
        lambda req: httpx.ConnectError("connection failed", request=req),
    ],
)
def test_fetch_latest_articles_transport_errors_propagate(exc_factory) -> None:
    """Verify timeout and connection failures propagate explicitly."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_factory(request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.RequestError):
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / Malformed or non-feed XML payload
@pytest.mark.parametrize(
    "payload", ["not xml at all <<<", "<html><body>Hi</body></html>"]
)
def test_fetch_latest_articles_malformed_feed_raises(payload: str) -> None:
    """Verify malformed XML or non-feed payloads raise FeedParseError."""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=payload))
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / Extract categories and tags from Atom schemes
# spectra-scenario: fetch-latest-articles / Extract categories and tags from Atom schemes / Scheme-based classification
def test_fetch_latest_articles_classifies_categories_and_tags_by_scheme() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert articles[0].categories == ["Backend", "PHP"]
    assert articles[0].tags == ["php"]


# spectra-scenario: fetch-latest-articles / Ignore category with missing or unexpected scheme
def test_fetch_latest_articles_ignores_unexpected_or_missing_scheme() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert articles[0].categories == ["AI"]
    assert articles[0].tags == []


# spectra-scenario: fetch-latest-articles / Deduplicate repeated terms within categories or tags
def test_fetch_latest_articles_deduplicates_category_and_tag_terms() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert articles[0].categories == ["Backend"]
    assert articles[0].tags == ["php", "ai"]


# spectra-scenario: fetch-latest-articles / Missing or unparseable published timestamp
def test_fetch_latest_articles_excludes_missing_or_unparseable_published() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert [article.title for article in articles] == ["Valid Post"]


# spectra-scenario: fetch-latest-articles / Return at most 5 articles sorted by published descending
# spectra-scenario: fetch-latest-articles / Return at most 5 articles sorted by published descending / Latest 5 selection
def test_fetch_latest_articles_sorts_by_published_desc_and_limits_to_5() -> None:
    """Verify top 5 articles are returned ordered by published descending, ignoring updated."""
    entries_data = [
        (
            "Post Nov 01",
            "https://forgetfulengineer.github.io/p1/",
            "2026-11-01T10:00:00Z",
            "2026-11-20T10:00:00Z",
        ),
        (
            "Post Nov 05",
            "https://forgetfulengineer.github.io/p5/",
            "2026-11-05T10:00:00Z",
            "2026-11-05T10:00:00Z",
        ),
        (
            "Post Nov 03",
            "https://forgetfulengineer.github.io/p3/",
            "2026-11-03T10:00:00Z",
            "2026-11-03T10:00:00Z",
        ),
        (
            "Post Nov 10",
            "https://forgetfulengineer.github.io/p10/",
            "2026-11-10T10:00:00Z",
            "2026-11-10T10:00:00Z",
        ),
        (
            "Post Nov 08",
            "https://forgetfulengineer.github.io/p8/",
            "2026-11-08T10:00:00Z",
            "2026-11-08T10:00:00Z",
        ),
        (
            "Post Nov 12",
            "https://forgetfulengineer.github.io/p12/",
            "2026-11-12T10:00:00Z",
            "2026-11-12T10:00:00Z",
        ),
        (
            "Post Nov 02",
            "https://forgetfulengineer.github.io/p2/",
            "2026-11-02T10:00:00Z",
            "2026-11-02T10:00:00Z",
        ),
    ]
    entries_xml = "\n".join(
        f"""  <entry>
    <title>{title}</title>
    <link href="{url}"/>
    <published>{pub}</published>
    <updated>{upd}</updated>
  </entry>"""
        for title, url, pub, upd in entries_data
    )
    xml = f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>T</title>{entries_xml}</feed>'

    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert [article.title for article in articles] == [
        "Post Nov 12",
        "Post Nov 10",
        "Post Nov 08",
        "Post Nov 05",
        "Post Nov 03",
    ]


# spectra-scenario: fetch-latest-articles / Deduplicate entries sharing the same URL
def test_fetch_latest_articles_deduplicates_by_url() -> None:
    """Verify duplicate entries sharing the same URL appear only once."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Duplicate Older</title>
    <link href="https://forgetfulengineer.github.io/same-post/"/>
    <published>2026-11-01T10:00:00Z</published>
  </entry>
  <entry>
    <title>Duplicate Newer</title>
    <link href="https://forgetfulengineer.github.io/same-post/"/>
    <published>2026-11-05T10:00:00Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "Duplicate Newer"


# spectra-scenario: fetch-latest-articles / Fewer than 5 valid entries in feed
def test_fetch_latest_articles_returns_fewer_than_5_when_feed_smaller() -> None:
    """Verify feeds with fewer than 5 valid entries return all valid entries sorted."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Older</title>
    <link href="https://forgetfulengineer.github.io/older/"/>
    <published>2026-11-01T10:00:00Z</published>
  </entry>
  <entry>
    <title>Newer</title>
    <link href="https://forgetfulengineer.github.io/newer/"/>
    <published>2026-11-10T10:00:00Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert [article.title for article in articles] == ["Newer", "Older"]


def test_fetch_latest_articles_from_representative_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify end-to-end Atom parsing using the representative fixture without network."""
    from datetime import date
    from pathlib import Path

    fixture_path = Path(__file__).parent / "fixtures" / "atom_sample.xml"
    fixture_xml = fixture_path.read_text(encoding="utf-8")
    checked_cover_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=fixture_xml)
        checked_cover_urls.append(str(request.url))
        if str(request.url).endswith("ai-agent-skills-guide.webp"):
            return httpx.Response(404)
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)

    original_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )

    articles = fetch_latest_articles()

    assert len(articles) == 5
    assert len(checked_cover_urls) == 5
    assert [article.title for article in articles] == [
        "【PHP】執行環境與 SAPI",
        "【AI】agent skills 安裝、管理、應用",
        "【PHP】重大資安漏洞：PHP2Shell",
        "移除 Git Repository",
        "uv CI 實戰",
    ]
    assert articles[0].published == date(2026, 11, 23)
    assert type(articles[0].published) is date
    assert (
        str(articles[0].cover)
        == "https://forgetfulengineer.github.io/gallery/covers/php-runtime-sapi.webp"
    )
    assert (
        str(articles[1].cover) == "https://forgetfulengineer.github.io/img/og_image.png"
    )
    assert articles[0].categories == ["Backend", "PHP"]
    assert articles[0].tags == ["php", "sapi"]
    assert articles[1].tags == ["ai"]
    assert articles[2].published == date(2026, 10, 28)
    assert articles[3].categories == []
    assert articles[3].tags == []


# spectra-scenario: fetch-latest-articles / Cover image loads successfully via HEAD
def test_fetch_latest_articles_resolves_cover_via_head() -> None:
    """Verify candidate .webp cover URL is kept when HEAD returns 200."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Test Feed</title>
  <entry>
    <title>Redirection</title>
    <link href="https://forgetfulengineer.github.io/Backend/Linux/Understanding-Data-Redirection/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
</feed>
"""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=xml)
        if request.method == "HEAD" and str(request.url) == expected_cover:
            return httpx.Response(200)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert str(articles[0].cover) == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image HEAD returns 405 and GET succeeds
def test_fetch_latest_articles_cover_head_405_falls_back_to_get() -> None:
    """Verify 405 on HEAD falls back to GET to confirm cover availability."""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        if str(request.url) == expected_cover:
            if request.method == "HEAD":
                return httpx.Response(405)
            if request.method == "GET":
                return httpx.Response(200)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert str(articles[0].cover) == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image returns 404 without unnecessary retries
def test_fetch_latest_articles_cover_404_falls_back_without_retrying() -> None:
    """Verify 404 cover falls back to og_image.png immediately without 3 retries."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        cover_attempts += 1
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert cover_attempts == 1
    assert (
        str(articles[0].cover) == "https://forgetfulengineer.github.io/img/og_image.png"
    )


# spectra-scenario: fetch-latest-articles / Cover image retries transient errors up to 3 times
def test_fetch_latest_articles_cover_retries_transient_errors_and_succeeds() -> None:
    """Verify transient cover errors retry up to 3 total attempts and succeed."""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        cover_attempts += 1
        if cover_attempts < 3:
            return httpx.Response(503)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert cover_attempts == 3
    assert str(articles[0].cover) == expected_cover


# spectra-scenario: fetch-latest-articles / Cover image falls back after 3 failed attempts
def test_fetch_latest_articles_cover_falls_back_after_3_failed_attempts() -> None:
    """Verify cover falls back to og_image.png after 3 failed transient attempts."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        cover_attempts += 1
        raise httpx.ReadTimeout("timeout", request=request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert cover_attempts == 3
    assert (
        str(articles[0].cover) == "https://forgetfulengineer.github.io/img/og_image.png"
    )


# spectra-scenario: fetch-latest-articles / Unfollowed 3xx cover response retries and falls back
def test_fetch_latest_articles_cover_unfollowed_3xx_retries_and_falls_back() -> None:
    """Verify 3xx without Location retries up to 3 attempts and falls back to og_image.png."""
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        cover_attempts += 1
        return httpx.Response(302)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert cover_attempts == 3
    assert (
        str(articles[0].cover) == "https://forgetfulengineer.github.io/img/og_image.png"
    )


# spectra-scenario: fetch-latest-articles / Unfollowed 3xx cover response recovers on retry
def test_fetch_latest_articles_cover_unfollowed_3xx_recovers_on_retry() -> None:
    """Verify 3xx without Location retries and keeps candidate cover when retry returns 200."""
    expected_cover = "https://forgetfulengineer.github.io/gallery/covers/test-post.webp"
    cover_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cover_attempts
        if request.url == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        cover_attempts += 1
        if cover_attempts == 1:
            return httpx.Response(302)
        return httpx.Response(200)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert cover_attempts == 2
    assert str(articles[0].cover) == expected_cover


# spectra-scenario: fetch-latest-articles / HTTP redirect response followed
# spectra-scenario: fetch-latest-articles / Follow an HTTP redirect to the Atom feed
def test_fetch_latest_articles_follows_http_redirects() -> None:
    """Verify 3xx redirect responses are followed to fetch and parse the target Atom feed."""
    redirect_target = "https://cdn.forgetfulengineer.github.io/atom.xml"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://forgetfulengineer.github.io/atom.xml":
            return httpx.Response(301, headers={"Location": redirect_target})
        if str(request.url) == redirect_target:
            return httpx.Response(200, text=MINIMAL_ATOM_XML)
        return httpx.Response(404)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "Test Post"


# spectra-scenario: fetch-latest-articles / Non-UTF-8 XML decoded via XML declaration
def test_fetch_latest_articles_decodes_non_utf8_xml_declaration() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "Café Notes"


# spectra-scenario: fetch-latest-articles / UTF-8 feed without Content-Type header or XML declaration
def test_fetch_latest_articles_decodes_utf8_without_content_type_or_xml_declaration() -> (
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
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "深入理解 Python 非同步編程"
    assert articles[0].categories == ["後端開發"]
    assert articles[0].tags == ["非同步"]


# spectra-scenario: fetch-latest-articles / UTF-8 feed without Content-Type header or XML declaration
def test_fetch_latest_articles_decodes_utf8_with_blank_content_type_header() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "中文測試標題"
    assert str(articles[0].url) == "https://forgetfulengineer.github.io/posts/zh-test/"
    assert articles[0].categories == ["系統架構"]
    assert articles[0].tags == ["測試"]


# spectra-scenario: fetch-latest-articles / Relative entry link resolved against final response URL
def test_fetch_latest_articles_resolves_relative_link_against_response_url() -> None:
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
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert str(articles[0].url) == "https://forgetfulengineer.github.io/posts/hello/"


# spectra-scenario: fetch-latest-articles / Relative entry link resolved against final response URL
def test_fetch_latest_articles_whitespace_content_location_falls_back_to_response_url() -> (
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
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert str(articles[0].url) == "https://forgetfulengineer.github.io/posts/hello/"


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
def test_fetch_latest_articles_resolves_relative_link_against_content_location(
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
        articles = fetch_latest_articles(feed_url=feed_url, client=client)

    assert len(articles) == 1
    assert str(articles[0].url) == expected_url


# spectra-scenario: fetch-latest-articles / Malformed or non-feed XML payload
def test_fetch_latest_articles_plain_text_not_treated_as_path_or_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-'<' plain text is passed as bytes and raises FeedParseError without external I/O."""
    import feedparser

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
            fetch_latest_articles(client=client)

    assert len(seen_inputs) == 1
    assert isinstance(seen_inputs[0], bytes)


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with only invalid entries
def test_fetch_latest_articles_bozo_with_only_invalid_entries_raises() -> None:
    """Verify bozo feed yielding only invalid entries raises FeedParseError instead of []."""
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
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / Valid empty Atom feed returns empty list
def test_fetch_latest_articles_valid_empty_feed_returns_empty_list() -> None:
    """Verify well-formed Atom feed with zero entries returns []."""
    empty_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Empty Feed</title>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=empty_xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert articles == []


# spectra-scenario: fetch-latest-articles / Preserve sub-second precision for intra-second sorting and deduplication
def test_fetch_latest_articles_sub_second_sorting_and_deduplication() -> None:
    """Verify fractional seconds are preserved for intra-second sorting and URL deduplication."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Sub-second Precision Feed</title>
  <entry>
    <title>First Earlier Subsecond</title>
    <link href="https://forgetfulengineer.github.io/posts/earlier/"/>
    <published>2026-11-23T11:04:22.100Z</published>
  </entry>
  <entry>
    <title>Older</title>
    <link href="https://forgetfulengineer.github.io/posts/dup/"/>
    <published>2026-11-23T11:04:22.200Z</published>
  </entry>
  <entry>
    <title>Newer</title>
    <link href="https://forgetfulengineer.github.io/posts/dup/"/>
    <published>2026-11-23T11:04:22.800Z</published>
  </entry>
  <entry>
    <title>Second Later Subsecond</title>
    <link href="https://forgetfulengineer.github.io/posts/later/"/>
    <published>2026-11-23T11:04:22.900Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert [a.title for a in articles] == [
        "Second Later Subsecond",
        "Newer",
        "First Earlier Subsecond",
    ]


# spectra-scenario: fetch-latest-articles / Fallback to published_parsed for non-ISO-8601 timestamps
def test_fetch_latest_articles_non_iso8601_published_fallback() -> None:
    """Verify RFC 2822 published timestamps still parse via feedparser published_parsed."""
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
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=rss_xml))
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].title == "RFC 2822 Post"
    assert articles[0].published.isoformat() == "2026-11-23"


# spectra-scenario: fetch-latest-articles / Ignore category with malformed scheme URI
def test_fetch_latest_articles_ignores_malformed_scheme_uri(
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
            articles = fetch_latest_articles(client=client)

    assert len(articles) == 1
    assert articles[0].categories == ["AI"]
    assert articles[0].tags == []
    assert any("scheme" in record.message.lower() for record in caplog.records)


# spectra-scenario: fetch-popular-articles / Match percent-encoded Unicode Atom URL against decoded Unicode Popular Path
# spectra-scenario: fetch-popular-articles / Preserve casing and reserved character encoding during canonical matching
# spectra-scenario: fetch-popular-articles / Preserve casing and reserved character encoding during canonical matching / Canonical matching and non-merging cases
@pytest.mark.parametrize(
    ("atom_path", "query_path", "should_match"),
    [
        ("/AI/%E4%B8%AD%E6%96%87/", "/AI/中文/", True),
        ("/AI/Why%3FTest%231/", "/AI/Why%3FTest%231/", True),
        ("/AI/Post-One/", "/ai/post-one/", False),
    ],
)
def test_fetch_articles_by_paths_canonical_matching(
    atom_path: str, query_path: str, should_match: bool
) -> None:
    """Verify canonical path matching for Unicode, reserved characters, and case sensitivity."""
    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Canonical Test Feed</title>
  <entry>
    <title>Target Post</title>
    <link href="https://forgetfulengineer.github.io{atom_path}"/>
    <published>2026-11-23T11:04:22Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_articles_by_paths([query_path], client=client)

    if should_match:
        assert len(articles) == 1
        assert articles[0].title == "Target Post"
    else:
        assert articles == []


# spectra-scenario: fetch-popular-articles / Select newest metadata when Atom Feed contains duplicate canonical paths
def test_fetch_articles_by_paths_selects_newest_duplicate_metadata() -> None:
    """Verify duplicate canonical paths select the entry with the latest published_at."""
    from datetime import date

    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Duplicate Feed</title>
  <entry>
    <title>Old Title</title>
    <link href="https://forgetfulengineer.github.io/AI/%E4%B8%AD%E6%96%87/"/>
    <published>2026-11-20T10:00:00Z</published>
    <category term="OldCat" scheme="https://forgetfulengineer.github.io/categories/OldCat/"/>
    <category term="old-tag" scheme="https://forgetfulengineer.github.io/tags/old-tag/"/>
  </entry>
  <entry>
    <title>New Title</title>
    <link href="https://forgetfulengineer.github.io/AI/中文/"/>
    <published>2026-11-25T12:30:00Z</published>
    <category term="NewCat" scheme="https://forgetfulengineer.github.io/categories/NewCat/"/>
    <category term="new-tag" scheme="https://forgetfulengineer.github.io/tags/new-tag/"/>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_articles_by_paths(["/AI/中文/"], client=client)

    assert len(articles) == 1
    assert articles[0].title == "New Title"
    assert articles[0].published == date(2026, 11, 25)
    assert articles[0].categories == ["NewCat"]
    assert articles[0].tags == ["new-tag"]


# spectra-scenario: fetch-popular-articles / Preserve first-appearing entry when duplicate entries share identical published_at
def test_fetch_articles_by_paths_preserves_first_entry_on_identical_published_at() -> (
    None
):
    """Verify duplicate canonical paths with identical published_at keep the first entry."""
    xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Tie Feed</title>
  <entry>
    <title>First Entry</title>
    <link href="https://forgetfulengineer.github.io/AI/%E4%B8%AD%E6%96%87/"/>
    <published>2026-11-25T12:30:00Z</published>
  </entry>
  <entry>
    <title>Second Entry</title>
    <link href="https://forgetfulengineer.github.io/AI/中文/"/>
    <published>2026-11-25T12:30:00Z</published>
  </entry>
</feed>
"""
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=xml))
    with _mock_client(transport) as client:
        articles = fetch_articles_by_paths(["/AI/中文/"], client=client)

    assert len(articles) == 1
    assert articles[0].title == "First Entry"


PARTIAL_BOZO_ATOM_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Truncated Feed</title>
  <entry>
    <title>Valid Entry Before Truncation</title>
    <link href="https://forgetfulengineer.github.io/Topic/Valid-Post/"/>
    <published>2026-11-23T11:04:22.000Z</published>
  </entry>
"""


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with partial entries is rejected
def test_fetch_latest_articles_bozo_with_partial_entries_raises() -> None:
    """Verify bozo feed with valid partial entries raises FeedParseError."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=PARTIAL_BOZO_ATOM_XML)
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / Bozo or versionless feed with partial entries is rejected
def test_fetch_latest_articles_versionless_feed_with_entries_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify versionless parsed feed with entries raises FeedParseError."""
    import feedparser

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
            fetch_latest_articles(client=client)


# spectra-scenario: fetch-latest-articles / NonXMLContentType feed with valid version continues parsing
def test_fetch_latest_articles_non_xml_content_type_with_version_succeeds() -> None:
    """Verify NonXMLContentType feed with valid version continues parsing."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            text=MINIMAL_ATOM_XML,
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
    )
    with _mock_client(transport) as client:
        articles = fetch_latest_articles(client=client)

    assert [article.title for article in articles] == ["Test Post"]


# spectra-scenario: fetch-popular-articles / Reject partially parsed Atom Feed instead of treating missing paths as Atom misses
def test_fetch_articles_by_paths_bozo_with_partial_entries_raises() -> None:
    """Verify bozo feed with partial entries raises FeedParseError in popular lookup."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text=PARTIAL_BOZO_ATOM_XML)
    )
    with _mock_client(transport) as client:
        with pytest.raises(FeedParseError):
            fetch_articles_by_paths(
                ["/Topic/Valid-Post/", "/Topic/Missing-Post/"],
                client=client,
            )


# spectra-scenario: fetch-popular-articles / Reject partially parsed Atom Feed instead of treating missing paths as Atom misses
def test_fetch_articles_by_paths_versionless_feed_with_entries_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify versionless parsed feed with entries raises FeedParseError in popular lookup."""
    import feedparser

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
            fetch_articles_by_paths(["/Topic/Valid-Post/"], client=client)


# spectra-scenario: fetch-popular-articles / Allow NonXMLContentType Atom Feed with valid version during popular path resolution
def test_fetch_articles_by_paths_non_xml_content_type_with_version_succeeds() -> None:
    """Verify NonXMLContentType feed with valid version works in popular lookup."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            text=MINIMAL_ATOM_XML,
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
    )
    with _mock_client(transport) as client:
        articles = fetch_articles_by_paths(["/test-post/"], client=client)

    assert [article.title for article in articles] == ["Test Post"]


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
def test_fetch_latest_articles_parse_error_redacts_url_secrets(
    feed_url: str,
    expected_present: str,
    unexpected_parts: tuple[str, ...],
    use_stub_client: bool,
) -> None:
    """Verify FeedParseError in fetch_latest_articles redacts URL secrets and malformed URLs."""
    if use_stub_client:

        class _StubClient:
            def get(self, url: str, *, follow_redirects: bool = True) -> httpx.Response:
                return httpx.Response(
                    200,
                    text="not xml at all <<<",
                    request=httpx.Request("GET", "https://example.com/atom.xml"),
                )

        with pytest.raises(FeedParseError) as exc_info:
            fetch_latest_articles(feed_url=feed_url, client=_StubClient())  # type: ignore[arg-type]
    else:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, text="not xml at all <<<")
        )
        with _mock_client(transport) as client:
            with pytest.raises(FeedParseError) as exc_info:
                fetch_latest_articles(feed_url=feed_url, client=client)

    message = str(exc_info.value)
    assert expected_present in message
    for secret in unexpected_parts:
        assert secret not in message


# spectra-scenario: fetch-popular-articles / Redact feed URL secrets and malformed URLs on parse failure during popular path resolution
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
def test_fetch_articles_by_paths_parse_error_redacts_url_secrets(
    feed_url: str,
    expected_present: str,
    unexpected_parts: tuple[str, ...],
    use_stub_client: bool,
) -> None:
    """Verify FeedParseError in fetch_articles_by_paths redacts URL secrets and malformed URLs."""
    if use_stub_client:

        class _StubClient:
            def get(self, url: str, *, follow_redirects: bool = True) -> httpx.Response:
                return httpx.Response(
                    200,
                    text="not xml at all <<<",
                    request=httpx.Request("GET", "https://example.com/atom.xml"),
                )

        with pytest.raises(FeedParseError) as exc_info:
            fetch_articles_by_paths(
                ["/test-post/"],
                feed_url=feed_url,
                client=_StubClient(),  # type: ignore[arg-type]
            )
    else:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, text="not xml at all <<<")
        )
        with _mock_client(transport) as client:
            with pytest.raises(FeedParseError) as exc_info:
                fetch_articles_by_paths(
                    ["/test-post/"], feed_url=feed_url, client=client
                )

    message = str(exc_info.value)
    assert expected_present in message
    for secret in unexpected_parts:
        assert secret not in message
