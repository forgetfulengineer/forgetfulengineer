# ruff: noqa: E501
import json
from datetime import date

import httpx
import pytest

from github_profile.fetchers.algolia import (
    AlgoliaConfigurationError,
    AlgoliaIntegrationError,
    resolve_algolia_record,
    search_algolia_records,
)
from github_profile.models.article import Article


def _response(results: list[dict[str, object]]) -> dict[str, object]:
    return {"results": results}


# spectra-scenario: fetch-popular-articles / Resolve an Atom miss with a canonical Algolia key
@pytest.mark.parametrize(
    ("path", "canonical", "slug"),
    [
        ("/AI/%70ost/", "/AI/post/", "post"),
        ("/Topic/100%2520done/", "/Topic/100%2520done/", "100%2520done"),
    ],
)
def test_algolia_uses_canonical_paths(
    monkeypatch: pytest.MonkeyPatch, path: str, canonical: str, slug: str
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "test-key")
    hit = {
        "title": "Post",
        "permalink": f"https://forgetfulengineer.github.io{canonical}",
        "slug": slug,
        "cover": "/cover.webp",
        "date": 1774254117,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["requests"][0]["query"] == slug
        return httpx.Response(200, json=_response([{"hits": [hit]}]))

    records = search_algolia_records([path], transport=httpx.MockTransport(handler))
    assert resolve_algolia_record(path, records[0]) is not None


# spectra-scenario: fetch-popular-articles / Send the specified slug-only Algolia operation
# spectra-scenario: fetch-popular-articles / Use the API key supplied by the runtime environment
def test_search_algolia_records_uses_slug_scoped_multi_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        payload = json.loads(request.content)
        assert payload["requests"] == [
            {
                "indexName": "Forgetful engineer",
                "query": "Analyzing-Five",
                "hitsPerPage": 5,
                "restrictSearchableAttributes": ["slug"],
                "attributesToRetrieve": [
                    "title",
                    "permalink",
                    "slug",
                    "categories",
                    "tags",
                    "cover",
                    "date",
                ],
            }
        ]
        return httpx.Response(
            200, json=_response([{"hits": [{"slug": "Analyzing-Five"}]}])
        )

    result = search_algolia_records(
        ["/Other/Analyzing-Five/"], transport=httpx.MockTransport(handler)
    )

    assert result == [[{"slug": "Analyzing-Five"}]]
    assert (
        str(captured[0].url) == "https://7zul91xzer-dsn.algolia.net/1/indexes/*/queries"
    )
    assert captured[0].headers["X-Algolia-Application-Id"] == "7ZUL91XZER"
    assert captured[0].headers["X-Algolia-API-Key"] == "search-key"


# spectra-scenario: fetch-popular-articles / Split more than 50 operations into ordered batches
def test_search_algolia_records_skips_empty_and_batches_at_fifty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    batch_sizes: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        count = len(json.loads(request.content)["requests"])
        batch_sizes.append(count)
        operations = json.loads(request.content)["requests"]
        return httpx.Response(
            200,
            json=_response(
                [{"hits": [{"slug": operation["query"]}]} for operation in operations]
            ),
        )

    assert search_algolia_records([], transport=httpx.MockTransport(handler)) == []
    result = search_algolia_records(
        [f"/Topic/post-{i}/" for i in range(51)],
        transport=httpx.MockTransport(handler),
    )

    assert batch_sizes == [50, 1]
    assert len(result) == 51
    assert [batch[0]["slug"] for batch in result] == [
        f"post-{index}" for index in range(51)
    ]


# spectra-scenario: fetch-popular-articles / Fail before sending a request when the API key is missing
def test_search_algolia_records_requires_runtime_environment_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ALGOLIA_SEARCH_API_KEY", raising=False)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_response([]))

    with pytest.raises(AlgoliaConfigurationError, match="ALGOLIA_SEARCH_API_KEY"):
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))

    assert calls == 0


# spectra-scenario: fetch-popular-articles / Surface authentication and permission errors without retry
@pytest.mark.parametrize("status", [401, 403])
def test_search_algolia_records_does_not_retry_auth_errors(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status)

    with pytest.raises(AlgoliaIntegrationError, match=f"HTTP {status}"):
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))

    assert calls == 1


# spectra-scenario: fetch-popular-articles / Honor a finite Retry-After on HTTP 429
def test_search_algolia_records_retries_429_using_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    sleeps: list[float] = []
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", sleeps.append)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json=_response([{"hits": []}]))

    assert search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler)
    ) == [[]]

    assert calls == 2
    assert sleeps == [2.0]


# spectra-scenario: fetch-popular-articles / Retry a transient failure a finite number of times
def test_search_algolia_records_stops_after_three_transient_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", lambda _: None)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    with pytest.raises(RuntimeError, match="after 3 attempts"):
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))

    assert calls == 3


# spectra-scenario: fetch-popular-articles / Retry a transient failure a finite number of times
def test_search_algolia_records_retries_server_errors_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", lambda _: None)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(503)
        return httpx.Response(200, json=_response([{"hits": []}]))

    assert search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler)
    ) == [[]]

    assert calls == 3


# spectra-scenario: fetch-popular-articles / Retry a transient failure a finite number of times
@pytest.mark.parametrize("error_type", [httpx.ConnectError, httpx.ReadTimeout])
def test_search_algolia_records_retries_transport_failures(
    monkeypatch: pytest.MonkeyPatch, error_type: type[Exception]
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", lambda _: None)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise error_type("temporary transport failure", request=request)
        return httpx.Response(200, json=_response([{"hits": []}]))

    assert search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler)
    ) == [[]]

    assert calls == 2


# spectra-scenario: fetch-popular-articles / Use exponential backoff for non-finite Retry-After values
@pytest.mark.parametrize("retry_after", ["NaN", "Infinity", "-Infinity"])
def test_search_algolia_records_uses_backoff_for_non_finite_retry_after(
    monkeypatch: pytest.MonkeyPatch, retry_after: str
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    sleeps: list[float] = []
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", sleeps.append)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": retry_after})
        return httpx.Response(200, json=_response([{"hits": []}]))

    assert search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler)
    ) == [[]]

    assert calls == 2
    assert sleeps == [0.1]


# spectra-scenario: fetch-popular-articles / Retry a remote protocol disconnect
def test_search_algolia_records_retries_remote_protocol_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", lambda _: None)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.RemoteProtocolError("remote disconnect", request=request)
        return httpx.Response(200, json=_response([{"hits": []}]))

    assert search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler)
    ) == [[]]

    assert calls == 2


# spectra-scenario: fetch-popular-articles / Surface exhausted remote protocol disconnect retries
def test_search_algolia_records_wraps_exhausted_remote_protocol_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    monkeypatch.setattr("github_profile.fetchers.algolia.time.sleep", lambda _: None)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.RemoteProtocolError("remote disconnect", request=request)

    with pytest.raises(AlgoliaIntegrationError) as exc_info:
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))

    assert calls == 3
    assert isinstance(exc_info.value.__cause__, httpx.RemoteProtocolError)


# spectra-scenario: fetch-popular-articles / Do not retry a client-side protocol error
def test_search_algolia_records_does_not_retry_local_protocol_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.LocalProtocolError("invalid client request", request=request)

    with pytest.raises(httpx.LocalProtocolError, match="invalid client request"):
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))

    assert calls == 1


# spectra-scenario: fetch-popular-articles / Surface malformed batch response
@pytest.mark.parametrize(
    "payload", ["not-json", {"unexpected": []}, {"results": [{"hits": "bad"}]}]
)
def test_search_algolia_records_rejects_invalid_response_schema(
    monkeypatch: pytest.MonkeyPatch, payload: object
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")

    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(payload, str):
            return httpx.Response(200, text=payload)
        return httpx.Response(200, json=payload)

    with pytest.raises(AlgoliaIntegrationError, match="Algolia returned"):
        search_algolia_records(["/Topic/post/"], transport=httpx.MockTransport(handler))


@pytest.fixture
def algolia_metadata_hit() -> dict[str, object]:
    return {
        "title": "Cloud models",
        "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
        "slug": "Analyzing-Five",
        "cover": "/cover.webp",
        "date": 1774254117,
    }


# spectra-scenario: fetch-popular-articles / Preserve supplied string lists
def test_resolve_algolia_record_preserves_category_and_tag_lists(
    algolia_metadata_hit: dict[str, object],
) -> None:
    hit = {
        **algolia_metadata_hit,
        "categories": ["Engineering"],
        "tags": ["Python", "API"],
    }

    article = resolve_algolia_record("/Other/Analyzing-Five/", [hit])

    assert article is not None
    assert article.categories == ["Engineering"]
    assert article.tags == ["Python", "API"]


# spectra-scenario: fetch-popular-articles / Reject invalid supplied category or tag values
@pytest.mark.parametrize("field", ["categories", "tags"])
@pytest.mark.parametrize("value", ["", 0, False, None, {}, ["valid", 123]])
def test_resolve_algolia_record_rejects_invalid_category_or_tag(
    algolia_metadata_hit: dict[str, object], field: str, value: object
) -> None:
    invalid_hit = {**algolia_metadata_hit, field: value}

    assert resolve_algolia_record("/Other/Analyzing-Five/", [invalid_hit]) is None
    assert (
        resolve_algolia_record("/Other/Analyzing-Five/", [algolia_metadata_hit])
        is not None
    )


# spectra-scenario: fetch-popular-articles / Accept one hit matching the expected HTTPS origin and path
# spectra-scenario: fetch-popular-articles / Normalize title, arrays, cover, and Unix date
def test_resolve_algolia_record_normalizes_record_into_article() -> None:
    article = resolve_algolia_record(
        "/Other/Analyzing-Five/",
        [
            {
                "title": "&#91;Develop&#93; Cloud models",
                "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/gallery/covers/actual-cover.webp",
                "date": 1774254117,
                "objectID": "ignored-id",
                "descriptionStrip": "ignored description",
            }
        ],
    )

    assert isinstance(article, Article)
    assert article.title == "[Develop] Cloud models"
    assert (
        str(article.url) == "https://forgetfulengineer.github.io/Other/Analyzing-Five/"
    )
    assert (
        str(article.cover)
        == "https://forgetfulengineer.github.io/gallery/covers/actual-cover.webp"
    )
    assert article.published == date(2026, 3, 23)
    assert type(article.published) is date
    assert article.categories == []
    assert article.tags == []
    assert set(article.model_dump()) == {
        "title",
        "url",
        "cover",
        "published",
        "categories",
        "tags",
    }


# spectra-scenario: fetch-popular-articles / Accept one hit matching the expected HTTPS origin and path
def test_resolve_algolia_record_accepts_explicit_default_https_port() -> None:
    article = resolve_algolia_record(
        "/Other/Analyzing-Five/",
        [
            {
                "title": "Cloud models",
                "permalink": "https://forgetfulengineer.github.io:443/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/cover.webp",
                "date": 1774254117,
            }
        ],
    )

    assert article is not None
    assert str(article.url).endswith("/Other/Analyzing-Five/")


# spectra-scenario: fetch-popular-articles / Reject same path on another host
# spectra-scenario: fetch-popular-articles / Reject non-HTTPS permalink
# spectra-scenario: fetch-popular-articles / Reject permalink with userinfo
# spectra-scenario: fetch-popular-articles / Reject non-default port
# spectra-scenario: fetch-popular-articles / Reject malformed permalink
@pytest.mark.parametrize(
    "permalink",
    [
        "https://external.example.test/Other/Analyzing-Five/",
        "http://forgetfulengineer.github.io/Other/Analyzing-Five/",
        "https://user:secret@forgetfulengineer.github.io/Other/Analyzing-Five/",
        "https://forgetfulengineer.github.io:8443/Other/Analyzing-Five/",
        "https://forgetfulengineer.github.io:0/Other/Analyzing-Five/",
        "https://forgetfulengineer.github.io:invalid/Other/Analyzing-Five/",
        "https://[invalid/Other/Analyzing-Five/",
    ],
)
def test_resolve_algolia_record_rejects_permalink_outside_site_origin(
    permalink: str,
) -> None:
    assert (
        resolve_algolia_record(
            "/Other/Analyzing-Five/",
            [
                {
                    "title": "Cloud models",
                    "permalink": permalink,
                    "slug": "Analyzing-Five",
                    "cover": "/cover.webp",
                    "date": 1774254117,
                }
            ],
        )
        is None
    )


# spectra-scenario: fetch-popular-articles / Reject case-different permalink Path
# spectra-scenario: fetch-popular-articles / Reject invalid Unix date or required metadata
@pytest.mark.parametrize(
    "hits",
    [
        [],
        [
            {
                "title": "Wrong case",
                "permalink": "https://forgetfulengineer.github.io/other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/cover.webp",
                "date": 1774254117,
            }
        ],
        [
            {
                "title": "Invalid date",
                "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/cover.webp",
                "date": "not-a-timestamp",
            }
        ],
        [
            {
                "title": "Malformed permalink",
                "permalink": "https://[invalid/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/cover.webp",
                "date": 1774254117,
            }
        ],
        [
            {
                "title": "Missing cover",
                "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "date": 1774254117,
            }
        ],
        [
            {
                "title": "",
                "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "/cover.webp",
                "date": 1774254117,
            }
        ],
    ],
)
def test_resolve_algolia_record_rejects_unmatched_or_invalid_hits(
    hits: list[dict[str, object]],
) -> None:
    assert resolve_algolia_record("/Other/Analyzing-Five/", hits) is None


# spectra-scenario: fetch-popular-articles / Mark multiple exact hits as a data anomaly
def test_resolve_algolia_record_rejects_multiple_exact_hits() -> None:
    hit = {
        "title": "Cloud models",
        "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
        "slug": "Analyzing-Five",
        "cover": "/cover.webp",
        "date": 1774254117,
    }
    assert resolve_algolia_record("/Other/Analyzing-Five/", [hit, hit]) is None


# spectra-scenario: fetch-popular-articles / Preserve an absolute cover URL
def test_resolve_algolia_record_keeps_absolute_cover_url() -> None:
    article = resolve_algolia_record(
        "/Other/Analyzing-Five/",
        [
            {
                "title": "Cloud models",
                "permalink": "https://forgetfulengineer.github.io/Other/Analyzing-Five/",
                "slug": "Analyzing-Five",
                "cover": "https://cdn.example.test/covers/actual.webp",
                "date": 1774254117,
            }
        ],
    )
    assert article is not None
    assert str(article.cover) == "https://cdn.example.test/covers/actual.webp"


# spectra-scenario: fetch-popular-articles / Use a positive finite request timeout
# spectra-scenario: fetch-popular-articles / Reject invalid Algolia timeout before request
@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("-inf"), float("nan")])
def test_search_algolia_records_rejects_invalid_timeout(
    monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=_response([{"hits": []}]))

    with pytest.raises(AlgoliaConfigurationError, match="positive finite"):
        search_algolia_records(
            ["/Topic/post/"], transport=httpx.MockTransport(handler), timeout=timeout
        )

    assert requests == []


# spectra-scenario: fetch-popular-articles / Apply the supplied timeout to every Algolia attempt
def test_search_algolia_records_passes_timeout_to_every_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALGOLIA_SEARCH_API_KEY", "search-key")
    request_timeouts: list[float | None] = []
    attempts = 0
    original_post = httpx.Client.post

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, json=_response([{"hits": []}]))

    def record_post(client: httpx.Client, url: str, **kwargs: object) -> httpx.Response:
        timeout = kwargs.get("timeout")
        request_timeouts.append(timeout if isinstance(timeout, float) else None)
        return original_post(client, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", record_post)
    result = search_algolia_records(
        ["/Topic/post/"], transport=httpx.MockTransport(handler), timeout=2.5
    )

    assert result == [[]]
    assert attempts == 2
    assert request_timeouts == [2.5, 2.5]
