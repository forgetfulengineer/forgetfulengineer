# ruff: noqa: E501
import json

import httpx
import pytest

import github_profile.fetchers.popular_articles as popular_articles_fetcher
from github_profile.fetchers.popular_articles import fetch_popular_article_results
from github_profile.models.popular_article import PopularArticle

ATOM_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Feed</title>
  <entry>
    <title>Atom title</title>
    <link href="https://forgetfulengineer.github.io/Topic/atom-post/"/>
    <published>2026-11-23T11:04:22Z</published>
  </entry>
</feed>
"""


# spectra-scenario: fetch-popular-articles / Use canonical keys without changing result identity
# spectra-scenario: fetch-popular-articles / Resolve equivalent inputs independently
# spectra-scenario: fetch-popular-articles / Skip lookup for an invalid path
def test_coordinator_preserves_inputs_and_uses_canonical_atom_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "test-key")
    algolia_requests: list[httpx.Request] = []

    def atom_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, text=ATOM_XML if request.url.path == "/atom.xml" else ""
        )

    def algolia_handler(request: httpx.Request) -> httpx.Response:
        algolia_requests.append(request)
        return httpx.Response(200, json={"results": []})

    popular = [
        PopularArticle(path="/Topic/%61tom-post/", rank=2),
        PopularArticle(path="/Topic/atom-post/", rank=1),
        PopularArticle(path="/Topic/%20/", rank=3),
    ]
    with httpx.Client(transport=httpx.MockTransport(atom_handler)) as client:
        results = fetch_popular_article_results(
            popular,
            client=client,
            algolia_transport=httpx.MockTransport(algolia_handler),
        )

    assert [(r.path, r.rank, r.metadata_source) for r in results] == [
        ("/Topic/%61tom-post/", 2, "atom"),
        ("/Topic/atom-post/", 1, "atom"),
        ("/Topic/%20/", 3, "fallback"),
    ]
    assert algolia_requests == []


# spectra-scenario: fetch-popular-articles / Resolve an Atom miss with a canonical Algolia key
def test_coordinator_resolves_algolia_with_canonical_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "test-key")

    def atom_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=ATOM_XML)

    def algolia_handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["requests"][0]["query"] == "algolia-post"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "hits": [
                            {
                                "title": "Algolia title",
                                "permalink": "https://forgetfulengineer.github.io/Topic/algolia-post/",
                                "slug": "algolia-post",
                                "cover": "/cover.webp",
                                "date": 1774254117,
                            }
                        ]
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(atom_handler)) as client:
        results = fetch_popular_article_results(
            [PopularArticle(path="/Topic/%61lgolia-post/", rank=1)],
            client=client,
            algolia_transport=httpx.MockTransport(algolia_handler),
        )

    assert [(r.path, r.rank, r.metadata_source) for r in results] == [
        ("/Topic/%61lgolia-post/", 1, "algolia")
    ]


# spectra-scenario: fetch-popular-articles / Reject non-finite or non-positive timeout before Atom request
@pytest.mark.parametrize(
    "timeout",
    [float("nan"), float("inf"), float("-inf"), 0.0, -1.0],
)
def test_fetch_popular_article_results_rejects_invalid_timeout_before_fetchers(
    monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    calls: list[str] = []

    def atom_fetcher(*args, **kwargs):
        calls.append("atom")
        return []

    def algolia_fetcher(*args, **kwargs):
        calls.append("algolia")
        return []

    monkeypatch.setattr(
        popular_articles_fetcher, "fetch_articles_by_paths", atom_fetcher
    )
    monkeypatch.setattr(
        popular_articles_fetcher, "search_algolia_records", algolia_fetcher
    )

    with pytest.raises(ValueError, match="timeout must be a positive finite value"):
        fetch_popular_article_results(
            [PopularArticle(path="/Topic/post/", rank=1)], timeout=timeout
        )

    assert calls == []


# spectra-scenario: fetch-popular-articles / Forward a valid timeout through the coordinator
def test_fetch_popular_article_results_forwards_valid_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeouts: list[float] = []

    def atom_fetcher(*args, timeout: float, **kwargs):
        timeouts.append(timeout)
        return []

    def algolia_fetcher(paths, *, timeout: float, **kwargs):
        timeouts.append(timeout)
        return [[] for _ in paths]

    monkeypatch.setattr(
        popular_articles_fetcher, "fetch_articles_by_paths", atom_fetcher
    )
    monkeypatch.setattr(
        popular_articles_fetcher, "search_algolia_records", algolia_fetcher
    )

    results = fetch_popular_article_results(
        [PopularArticle(path="/Topic/post/", rank=1)], timeout=2.75
    )

    assert len(results) == 1
    assert timeouts == [2.75, 2.75]


# spectra-scenario: fetch-popular-articles / Query Algolia only for Popular Paths missing from Atom
# spectra-scenario: fetch-popular-articles / Preserve an unresolved Popular Path
def test_fetch_popular_article_results_is_atom_first_and_preserves_rank(
    monkeypatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "runtime-key")
    query_slugs: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/atom.xml":
            return httpx.Response(200, text=ATOM_XML)
        if request.method != "POST":
            return httpx.Response(200)
        payload = json.loads(request.content)
        query_slugs.extend(item["query"] for item in payload["requests"])
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "hits": [
                            {
                                "title": "Algolia title",
                                "permalink": "https://forgetfulengineer.github.io/Topic/algolia-post/",
                                "slug": "algolia-post",
                                "cover": "/cover.webp",
                                "date": 1774254117,
                            }
                        ]
                    },
                    {"hits": []},
                ]
            },
        )

    popular = [
        PopularArticle(path="/Topic/atom-post/", rank=1),
        PopularArticle(path="/Topic/algolia-post/", rank=2),
        PopularArticle(path="/Topic/missing-post/", rank=3),
    ]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = fetch_popular_article_results(
            popular,
            client=client,
            algolia_transport=httpx.MockTransport(handler),
        )

    assert [(item.path, item.rank) for item in results] == [
        ("/Topic/atom-post/", 1),
        ("/Topic/algolia-post/", 2),
        ("/Topic/missing-post/", 3),
    ]
    assert [item.metadata_source for item in results] == ["atom", "algolia", "fallback"]
    assert [item.article.title if item.article else None for item in results] == [
        "Atom title",
        "Algolia title",
        None,
    ]
    assert query_slugs == ["algolia-post", "missing-post"]


# spectra-scenario: fetch-popular-articles / Skip Algolia when Atom resolved every Popular Path
def test_fetch_popular_article_results_skips_algolia_when_all_paths_are_in_atom() -> (
    None
):
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET" and request.url.path == "/atom.xml":
            return httpx.Response(200, text=ATOM_XML)
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = fetch_popular_article_results(
            [PopularArticle(path="/Topic/atom-post/", rank=1)], client=client
        )

    assert len(results) == 1
    assert results[0].metadata_source == "atom"
    assert "POST" not in methods


# spectra-scenario: fetch-popular-articles / Isolate Algolia from Atom client credentials and defaults
def test_fetch_popular_article_results_isolates_algolia_client_defaults(
    monkeypatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "runtime-key")
    atom_requests: list[httpx.Request] = []
    algolia_requests: list[httpx.Request] = []

    def atom_handler(request: httpx.Request) -> httpx.Response:
        atom_requests.append(request)
        return httpx.Response(200, text=ATOM_XML)

    def algolia_handler(request: httpx.Request) -> httpx.Response:
        algolia_requests.append(request)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "hits": [
                            {
                                "title": "Algolia title",
                                "permalink": "https://forgetfulengineer.github.io/Topic/algolia-post/",
                                "slug": "algolia-post",
                                "cover": "/cover.webp",
                                "date": 1774254117,
                            }
                        ]
                    }
                ]
            },
        )

    with httpx.Client(
        auth=("atom-user", "atom-password"),
        headers={"X-Internal-Secret": "atom-secret"},
        transport=httpx.MockTransport(atom_handler),
    ) as client:
        results = fetch_popular_article_results(
            [PopularArticle(path="/Topic/algolia-post/", rank=1)],
            client=client,
            algolia_transport=httpx.MockTransport(algolia_handler),
        )

    assert atom_requests[0].headers["authorization"].startswith("Basic ")
    assert atom_requests[0].headers["x-internal-secret"] == "atom-secret"
    assert len(algolia_requests) == 1
    assert "authorization" not in algolia_requests[0].headers
    assert "x-internal-secret" not in algolia_requests[0].headers
    assert algolia_requests[0].headers["x-algolia-api-key"] == "runtime-key"
    assert results[0].metadata_source == "algolia"


# spectra-scenario: fetch-popular-articles / Match percent-encoded Unicode Atom URL against decoded Unicode Popular Path
# spectra-scenario: fetch-popular-articles / Preserve casing and reserved character encoding during canonical matching
def test_fetch_popular_article_results_matches_percent_encoded_unicode_and_reserved_chars() -> (
    None
):
    """Verify decoded Unicode, case sensitivity, and %3F/%23 paths match Atom without Algolia."""
    unicode_feed_xml = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Feed</title>
  <entry>
    <title>中文文章標題</title>
    <link href="https://forgetfulengineer.github.io/2025/01/01/%E4%B8%AD%E6%96%87%E6%96%87%E7%AB%A0/"/>
    <published>2026-11-23T11:04:22Z</published>
  </entry>
  <entry>
    <title>Reserved Chars Title</title>
    <link href="https://forgetfulengineer.github.io/AI/Why%3FTest%231/"/>
    <published>2026-11-24T11:04:22Z</published>
  </entry>
</feed>
"""
    algolia_called = False

    def atom_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/atom.xml":
            return httpx.Response(200, text=unicode_feed_xml)
        return httpx.Response(200)

    def algolia_handler(request: httpx.Request) -> httpx.Response:
        nonlocal algolia_called
        algolia_called = True
        return httpx.Response(200, json={"results": []})

    popular = [
        PopularArticle(path="/2025/01/01/中文文章/", rank=1),
        PopularArticle(path="/AI/Why%3FTest%231/", rank=2),
    ]
    with httpx.Client(transport=httpx.MockTransport(atom_handler)) as client:
        results = fetch_popular_article_results(
            popular,
            client=client,
            algolia_transport=httpx.MockTransport(algolia_handler),
        )

    assert algolia_called is False
    assert [(item.path, item.rank, item.metadata_source) for item in results] == [
        ("/2025/01/01/中文文章/", 1, "atom"),
        ("/AI/Why%3FTest%231/", 2, "atom"),
    ]
    assert [item.article.title if item.article else None for item in results] == [
        "中文文章標題",
        "Reserved Chars Title",
    ]
