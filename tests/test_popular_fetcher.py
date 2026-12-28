# ruff: noqa: E501
import gzip
import json
import logging
from collections.abc import Iterator
from unittest.mock import Mock

import httpx
import pytest

from github_profile.fetchers.popular import (
    DEFAULT_POPULAR_API_URL,
    PopularApiError,
    _sanitize_url_for_error,
    fetch_popular_articles,
    normalize_popular_path,
)
from github_profile.models.popular_article import PopularArticle


def _mock_client(handler: httpx.MockTransport) -> httpx.Client:
    def _streaming_handler(request: httpx.Request) -> httpx.Response:
        response = handler.handle_request(request)
        if not response.is_stream_consumed:
            return response

        return httpx.Response(
            response.status_code,
            headers=response.headers,
            stream=httpx.ByteStream(response.content),
            extensions=response.extensions,
            request=request,
        )

    return httpx.Client(transport=httpx.MockTransport(_streaming_handler))


def _success_payload(
    month: list[dict[str, object]],
    all_time: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "code": "SUCCESS",
        "message": "Query successful",
        "data": {
            "month": month,
            "allTime": all_time
            if all_time is not None
            else [{"path": "/AllTime/only/", "pageviews": 9999}],
        },
    }


# spectra-scenario: fetch-popular-articles / Successful HTTP 200 fetch and parse
@pytest.mark.parametrize("content_encoding", [None, "identity"])
def test_fetch_popular_articles_http_200_success(
    content_encoding: str | None,
) -> None:
    """Verify HTTP 200 JSON is fetched, parsed, and returned as PopularArticle list."""
    payload = _success_payload(
        month=[
            {"path": "/AI/antigravity-ide-conversation-recovery/", "pageviews": 176},
            {"path": "/Other/Tool/Unix-imestamp-Conversion/", "pageviews": 117},
        ]
    )
    requested_urls: list[str] = []
    requested_accept_encodings: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        requested_accept_encodings.append(request.headers.get("accept-encoding"))
        headers = (
            {} if content_encoding is None else {"Content-Encoding": content_encoding}
        )
        return httpx.Response(200, json=payload, headers=headers)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_popular_articles(client=client)

    assert requested_urls == [DEFAULT_POPULAR_API_URL]
    assert requested_accept_encodings == ["identity"]
    assert articles == [
        PopularArticle(path="/AI/antigravity-ide-conversation-recovery/", rank=1),
        PopularArticle(path="/Other/Tool/Unix-imestamp-Conversion/", rank=2),
    ]


# spectra-scenario: fetch-popular-articles / Successful HTTP 200 fetch and parse
def test_fetch_popular_articles_accepts_response_at_exact_size_limit() -> None:
    """Verify a valid response whose body is exactly 1 MiB is accepted."""
    size_limit = 1_048_576
    payload = json.dumps(
        _success_payload(month=[{"path": "/AI/post-1/", "pageviews": 10}])
    ).encode()
    body = payload + b" " * (size_limit - len(payload))

    with _mock_client(
        httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    ) as client:
        articles = fetch_popular_articles(client=client)

    assert len(body) == size_limit
    assert articles == [PopularArticle(path="/AI/post-1/", rank=1)]


# spectra-scenario: fetch-popular-articles / Reject response with Content-Length above the limit
@pytest.mark.parametrize("status_code", [200, 502])
@pytest.mark.parametrize(
    "content_length",
    [
        str(1_048_577),
        pytest.param("9" * 5_000, id="very-large-content-length"),
    ],
)
def test_fetch_popular_articles_rejects_oversized_content_length(
    status_code: int, content_length: str
) -> None:
    """Verify oversized Content-Length is rejected before reading the body."""

    class _TrackedStream(httpx.SyncByteStream):
        was_read = False

        def __iter__(self) -> Iterator[bytes]:
            self.was_read = True
            yield b"body must not be read"

        def close(self) -> None:
            pass

    stream = _TrackedStream()

    with _mock_client(
        httpx.MockTransport(
            lambda request: httpx.Response(
                status_code,
                headers={"Content-Length": content_length},
                stream=stream,
            )
        )
    ) as client:
        with pytest.raises(PopularApiError, match="size limit"):
            fetch_popular_articles(client=client)

    assert stream.was_read is False


# spectra-scenario: fetch-popular-articles / Reject streamed body above the limit without Content-Length
@pytest.mark.parametrize("content_length", [None, "invalid"])
def test_fetch_popular_articles_rejects_oversized_stream_without_valid_length(
    content_length: str | None,
) -> None:
    """Verify raw response bytes are limited when Content-Length is unusable."""

    class _TrackedStream(httpx.SyncByteStream):
        yielded_chunks = 0

        def __iter__(self) -> Iterator[bytes]:
            for chunk in (
                b"x" * 1_048_576,
                b"y" * (64 * 1024),
                b"must not be read",
            ):
                self.yielded_chunks += 1
                yield chunk

        def close(self) -> None:
            pass

    stream = _TrackedStream()
    headers = {} if content_length is None else {"Content-Length": content_length}

    with _mock_client(
        httpx.MockTransport(
            lambda request: httpx.Response(200, headers=headers, stream=stream)
        )
    ) as client:
        with pytest.raises(PopularApiError, match="size limit"):
            fetch_popular_articles(client=client)

    assert stream.yielded_chunks == 2


# spectra-scenario: fetch-popular-articles / Reject compressed response before reading its body
@pytest.mark.parametrize("status_code", [200, 502])
def test_fetch_popular_articles_rejects_compressed_body_before_reading(
    status_code: int,
) -> None:
    """Verify unsupported content encoding is rejected without body iteration."""

    class _TrackedStream(httpx.SyncByteStream):
        was_read = False

        def __iter__(self) -> Iterator[bytes]:
            self.was_read = True
            yield gzip.compress(b"{}")

        def close(self) -> None:
            pass

    stream = _TrackedStream()

    with _mock_client(
        httpx.MockTransport(
            lambda request: httpx.Response(
                status_code,
                headers={"Content-Encoding": "gzip"},
                stream=stream,
            )
        )
    ) as client:
        with pytest.raises(PopularApiError, match="Content-Encoding"):
            fetch_popular_articles(client=client)

    assert stream.was_read is False


# spectra-scenario: fetch-popular-articles / Follow a valid redirect after checking each response
# spectra-scenario: fetch-popular-articles / Close each redirect response before requesting the next hop
def test_fetch_popular_articles_checks_and_closes_each_redirect_response() -> None:
    """Verify redirect bodies are checked and closed before the next request."""
    payload = _success_payload(month=[{"path": "/AI/post-1/", "pageviews": 10}])
    requests: list[httpx.Request] = []

    class _TrackedStream(httpx.SyncByteStream):
        closed = False

        def __iter__(self) -> Iterator[bytes]:
            yield b"bounded redirect response"

        def close(self) -> None:
            self.closed = True

    redirect_stream = _TrackedStream()

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/popular-posts":
            return httpx.Response(
                302,
                headers={"Location": "/api/final", "Content-Encoding": "identity"},
                stream=redirect_stream,
                request=request,
            )

        assert redirect_stream.closed is True
        return httpx.Response(200, json=payload, request=request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        articles = fetch_popular_articles(client=client)

    assert [str(request.url) for request in requests] == [
        DEFAULT_POPULAR_API_URL,
        "https://forgetfulengineer-ga-data.netlify.app/api/final",
    ]
    assert [request.headers.get("accept-encoding") for request in requests] == [
        "identity",
        "identity",
    ]
    assert redirect_stream.closed is True
    assert articles == [PopularArticle(path="/AI/post-1/", rank=1)]


# spectra-scenario: fetch-popular-articles / Reject oversized Content-Length on an intermediate redirect response
def test_fetch_popular_articles_rejects_oversized_redirect_content_length() -> None:
    """Verify an oversized redirect response cannot trigger its target request."""
    requested_urls: list[str] = []

    class _TrackedStream(httpx.SyncByteStream):
        was_read = False

        def __iter__(self) -> Iterator[bytes]:
            self.was_read = True
            yield b"must not be read"

        def close(self) -> None:
            pass

    stream = _TrackedStream()

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "/api/final", "Content-Length": "1048577"},
            stream=stream,
            request=request,
        )

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(PopularApiError, match="size limit"):
            fetch_popular_articles(client=client)

    assert requested_urls == [DEFAULT_POPULAR_API_URL]
    assert stream.was_read is False


# spectra-scenario: fetch-popular-articles / Reject an oversized streamed intermediate redirect response
def test_fetch_popular_articles_rejects_oversized_redirect_stream() -> None:
    """Verify an oversized redirect stream is rejected before its target request."""
    requested_urls: list[str] = []

    class _TrackedStream(httpx.SyncByteStream):
        yielded_chunks = 0

        def __iter__(self) -> Iterator[bytes]:
            for chunk in (b"x" * 1_048_576, b"y" * (64 * 1024)):
                self.yielded_chunks += 1
                yield chunk

        def close(self) -> None:
            pass

    stream = _TrackedStream()

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "/api/final"},
            stream=stream,
            request=request,
        )

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(PopularApiError, match="size limit"):
            fetch_popular_articles(client=client)

    assert requested_urls == [DEFAULT_POPULAR_API_URL]
    assert stream.yielded_chunks == 2


# spectra-scenario: fetch-popular-articles / Reject unsupported encoding on an intermediate redirect response
def test_fetch_popular_articles_rejects_encoded_redirect_before_target() -> None:
    """Verify an encoded redirect response is rejected before its target request."""
    requested_urls: list[str] = []

    class _TrackedStream(httpx.SyncByteStream):
        was_read = False

        def __iter__(self) -> Iterator[bytes]:
            self.was_read = True
            yield gzip.compress(b"redirect body")

        def close(self) -> None:
            pass

    stream = _TrackedStream()

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "/api/final", "Content-Encoding": "gzip"},
            stream=stream,
            request=request,
        )

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(PopularApiError, match="Content-Encoding"):
            fetch_popular_articles(client=client)

    assert requested_urls == [DEFAULT_POPULAR_API_URL]
    assert stream.was_read is False


# spectra-scenario: fetch-popular-articles / Enforce configured redirect limit with HTTPX error semantics
def test_fetch_popular_articles_uses_client_redirect_limit() -> None:
    """Verify client.max_redirects limits requests with HTTPX's error type."""
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(
            302,
            headers={"Location": "/api/next"},
            stream=httpx.ByteStream(b"bounded redirect"),
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        max_redirects=1,
    ) as client:
        with pytest.raises(httpx.TooManyRedirects):
            fetch_popular_articles(client=client)

    assert requested_urls == [
        DEFAULT_POPULAR_API_URL,
        "https://forgetfulengineer-ga-data.netlify.app/api/next",
    ]


def test_fetch_popular_articles_creates_managed_client_when_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify default short-lived httpx.Client is created and closed when omitted."""
    payload = _success_payload(month=[{"path": "/AI/post-1/", "pageviews": 10}])
    created_timeouts: list[float] = []
    closed_flags: list[bool] = []

    class _TrackedClient(httpx.Client):
        def __init__(self, *, timeout: float) -> None:
            created_timeouts.append(timeout)
            super().__init__(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(
                        200,
                        headers={"Content-Type": "application/json"},
                        stream=httpx.ByteStream(json.dumps(payload).encode()),
                    )
                ),
                timeout=timeout,
            )

        def __exit__(self, *args: object) -> None:
            super().__exit__(*args)
            closed_flags.append(self.is_closed)

    monkeypatch.setattr(httpx, "Client", _TrackedClient)

    articles = fetch_popular_articles(timeout=7.5)

    assert created_timeouts == [7.5]
    assert closed_flags == [True]
    assert articles == [PopularArticle(path="/AI/post-1/", rank=1)]


@pytest.mark.parametrize("bad_limit", [0, -1])
def test_fetch_popular_articles_invalid_limit_raises(bad_limit: int) -> None:
    """Verify limit <= 0 raises ValueError."""
    with pytest.raises(ValueError, match="limit"):
        fetch_popular_articles(limit=bad_limit)


# spectra-scenario: fetch-popular-articles / Reject invalid Popular API timeout before request
@pytest.mark.parametrize(
    "bad_timeout",
    [float("nan"), float("inf"), float("-inf"), 0.0, -5.0],
)
def test_fetch_popular_articles_invalid_timeout_raises(bad_timeout: float) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=_success_payload(month=[]))

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="timeout"):
            fetch_popular_articles(client=client, timeout=bad_timeout)

    assert requests == []


# spectra-scenario: fetch-popular-articles / Preserve API order, limit to 5, and assign 1-based contiguous rank
def test_fetch_popular_articles_preserves_order_limits_to_5_and_ignores_all_time() -> (
    None
):
    """Verify API order is preserved, only top 5 returned, allTime/pageviews ignored."""
    month_entries = [
        {"path": "/AI/low-views-first/", "pageviews": 5},
        {"path": "/Backend/high-views-second/", "pageviews": 900},
        {"path": "/Other/third/", "pageviews": 40},
        {"path": "/AI/fourth/", "pageviews": 30},
        {"path": "/AI/fifth/", "pageviews": 20},
        {"path": "/AI/sixth-excluded/", "pageviews": 10},
    ]
    all_time_entries = [
        {"path": "/AllTime/top-1/", "pageviews": 99999},
        {"path": "/AllTime/top-2/", "pageviews": 88888},
    ]
    payload = _success_payload(month=month_entries, all_time=all_time_entries)

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with _mock_client(transport) as client:
        articles = fetch_popular_articles(client=client)

    assert len(articles) == 5
    assert [article.model_dump() for article in articles] == [
        {"path": "/AI/low-views-first/", "rank": 1},
        {"path": "/Backend/high-views-second/", "rank": 2},
        {"path": "/Other/third/", "rank": 3},
        {"path": "/AI/fourth/", "rank": 4},
        {"path": "/AI/fifth/", "rank": 5},
    ]
    for article in articles:
        assert "pageviews" not in article.model_dump()
        assert not hasattr(article, "pageviews")
        assert not hasattr(article, "allTime")


# spectra-scenario: fetch-popular-articles / Preserve API order, limit to 5, and assign 1-based contiguous rank / Top 5 extraction and contiguous ranking after skipping invalid/duplicate entries
# spectra-scenario: fetch-popular-articles / Skip paths with whitespace in decoded segments and retain contiguous ranking
def test_fetch_popular_articles_contiguous_rank_after_skipping_invalid_and_duplicates() -> (
    None
):
    """Verify invalid and duplicate entries are skipped with contiguous 1..5 ranks."""
    payload = _success_payload(
        month=[
            {"path": "/AI/post-1/", "pageviews": 10},
            {"path": "", "pageviews": 50},
            {"path": "/AI/post%09/", "pageviews": 45},
            {"path": "/AI/post%20/", "pageviews": 42},
            {"path": "AI/post-1", "pageviews": 40},
            {"path": "/Backend/post-2/", "pageviews": 30},
            {"path": "/Other/post-3/", "pageviews": 20},
            {"path": "/AI/post-4/", "pageviews": 15},
            {"path": "/AI/post-5/", "pageviews": 12},
            {"path": "/AI/post-6/", "pageviews": 8},
        ]
    )

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with _mock_client(transport) as client:
        articles = fetch_popular_articles(client=client, limit=5)

    assert articles == [
        PopularArticle(path="/AI/post-1/", rank=1),
        PopularArticle(path="/Backend/post-2/", rank=2),
        PopularArticle(path="/Other/post-3/", rank=3),
        PopularArticle(path="/AI/post-4/", rank=4),
        PopularArticle(path="/AI/post-5/", rank=5),
    ]


# spectra-scenario: fetch-popular-articles / Empty monthly list returns empty list
def test_fetch_popular_articles_empty_month_returns_empty_list() -> None:
    """Verify empty data.month returns [] even if data.allTime has items."""
    payload = _success_payload(
        month=[],
        all_time=[{"path": "/AllTime/only/", "pageviews": 500}],
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with _mock_client(transport) as client:
        articles = fetch_popular_articles(client=client)

    assert articles == []


# spectra-scenario: fetch-popular-articles / Normalize path format variations while preserving case
def test_fetch_popular_articles_normalizes_and_deduplicates_equivalent_paths() -> None:
    """Verify equivalent path formats deduplicate while preserving case."""
    payload = _success_payload(
        month=[
            {"path": "AI/My-Post", "pageviews": 100},
            {"path": "/AI/My-Post/?utm_source=x#top", "pageviews": 90},
            {"path": "/AI//%4dy-Post/", "pageviews": 80},
            {"path": "/Other/Case-Preserved/", "pageviews": 70},
        ]
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with _mock_client(transport) as client:
        articles = fetch_popular_articles(client=client)

    assert articles == [
        PopularArticle(path="/AI/My-Post/", rank=1),
        PopularArticle(path="/Other/Case-Preserved/", rank=2),
    ]


# spectra-scenario: fetch-popular-articles / Normalize path format variations while preserving case / Path normalization and invalid path rejection
# spectra-scenario: fetch-popular-articles / Trim surrounding input whitespace and ignore query or fragment whitespace
# spectra-scenario: fetch-popular-articles / Trim surrounding input whitespace and ignore query or fragment whitespace / Whitespace outside path segments
@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        (
            "AI/antigravity-ide-conversation-recovery",
            "/AI/antigravity-ide-conversation-recovery/",
        ),
        (
            "/Other//Tool/Unix-imestamp-Conversion/",
            "/Other/Tool/Unix-imestamp-Conversion/",
        ),
        ("/AI/post/?utm_source=github#top", "/AI/post/"),
        ("/AI/%70ost/", "/AI/post/"),
        ("/AI/post;v=1", "/AI/post;v=1/"),
        ("/AI/post%3Bv=1", "/AI/post;v=1/"),
        ("/AI/post;v=1?q=1#top", "/AI/post;v=1/"),
        ("/AI/post%3Bv=1?q=1#top", "/AI/post;v=1/"),
        ("/AI/post%3Fx=1/", "/AI/post%3Fx=1/"),
        ("/AI/post%23top/", "/AI/post%23top/"),
        ("", None),
        ("/", None),
        ("https://forgetfulengineer.github.io/AI/post/", None),
        ("//Other//Tool/Unix-imestamp-Conversion/", None),
        ("//localhost/AI/post/", None),
        ("//cdn.example.com/AI/post/", None),
        ("%2F%2Fevil.com/AI/post/", None),
        ("https%3A//evil.com/AI/post/", None),
        ("https%3A%2F%2Fevil.com%2FAI%2Fpost%2F", None),
        ("/AI/../secret/", None),
        ("/AI/./post/", None),
        ("/AI/post%09/", None),
        ("/AI/post%20/", None),
        ("  /AI/post/  ", "/AI/post/"),
        ("/AI/post/?q=two words#section one", "/AI/post/"),
    ],
)
def test_normalize_popular_path_cases(raw_path: str, expected: str | None) -> None:
    """Verify path normalization and invalid path rejection rules."""
    assert normalize_popular_path(raw_path) == expected


# spectra-scenario: fetch-popular-articles / Repeated normalization preserves encoded percent signs
# spectra-scenario: fetch-popular-articles / Preserve reserved characters and Unicode across normalization
# spectra-scenario: fetch-popular-articles / Reject a decoded space
@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("/AI/%70ost/", "/AI/post/"),
        ("/Topic/100%2520done/", "/Topic/100%2520done/"),
        ("/AI/%25/", "/AI/%25/"),
        ("/AI/%3F%23/", "/AI/%3F%23/"),
        ("/AI/%E4%B8%AD%E6%96%87/", "/AI/中文/"),
        ("/Topic/100%20done/", None),
    ],
)
def test_normalize_popular_path_is_idempotent(
    raw_path: str, expected: str | None
) -> None:
    normalized = normalize_popular_path(raw_path)
    assert normalized == expected
    if normalized is not None:
        assert normalize_popular_path(normalized) == normalized


def test_fetch_popular_articles_skips_non_dict_or_missing_path_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify malformed month entries are logged and skipped without crashing."""
    payload = _success_payload(
        month=[
            "not-a-dict",  # type: ignore[list-item]
            {"pageviews": 20},
            {"path": "   ", "pageviews": 10},
            {"path": "/AI/valid-post/", "pageviews": 5},
        ]
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with caplog.at_level(logging.WARNING):
        with _mock_client(transport) as client:
            articles = fetch_popular_articles(client=client)

    assert articles == [PopularArticle(path="/AI/valid-post/", rank=1)]
    assert len(caplog.records) >= 1


# spectra-scenario: fetch-popular-articles / Non-200 API error response with optional fields
@pytest.mark.parametrize(
    ("status_code", "body"),
    [
        (
            404,
            {
                "code": "NOT_FOUND",
                "message": "Endpoint not found",
                "data": None,
                "errors": {},
            },
        ),
        (405, {"code": "METHOD_NOT_ALLOWED", "message": "Method not allowed"}),
        (403, {"code": "CORS_FORBIDDEN"}),
        (500, {"code": "INTERNAL_SERVER_ERROR", "message": "Boom", "data": None}),
        (502, "Bad Gateway"),
    ],
)
def test_fetch_popular_articles_non_200_raises_popular_api_error(
    status_code: int, body: dict[str, object] | str
) -> None:
    """Verify non-200 HTTP responses raise PopularApiError without assuming optional fields."""

    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(body, dict):
            return httpx.Response(status_code, json=body)
        return httpx.Response(status_code, text=body)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(PopularApiError, match=str(status_code)) as exc_info:
            fetch_popular_articles(client=client)

    if isinstance(body, dict):
        message = str(exc_info.value)
        if isinstance(body.get("code"), str):
            assert body["code"] in message
        if isinstance(body.get("message"), str):
            assert body["message"] in message


# spectra-scenario: fetch-popular-articles / Non-200 JSON recursion error falls back to HTTP status
def test_fetch_popular_articles_non_200_json_recursion_error_falls_back_to_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify a JSON recursion error falls back to the HTTP status message."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(502, content=b'{"code":"ERR","message":"bad"}')
    )

    json_loads = Mock(side_effect=RecursionError("Stack overflow while decoding JSON"))
    monkeypatch.setattr("github_profile.fetchers.popular.json.loads", json_loads)

    with _mock_client(transport) as client:
        with pytest.raises(PopularApiError) as exc_info:
            fetch_popular_articles(client=client)

    json_loads.assert_called_once()
    assert str(exc_info.value) == "Popular API request failed (HTTP 502)"


# spectra-scenario: fetch-popular-articles / HTTP 200 JSON recursion error raises sanitized PopularApiError
def test_fetch_popular_articles_http_200_json_recursion_error_raises_sanitized_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify a JSON recursion error raises a sanitized PopularApiError."""
    api_url = "https://user:secret@example.com/api?token=abc#section"
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b"{}"))

    json_loads = Mock(side_effect=RecursionError("Stack overflow while decoding JSON"))
    monkeypatch.setattr("github_profile.fetchers.popular.json.loads", json_loads)

    with _mock_client(transport) as client:
        with pytest.raises(PopularApiError) as exc_info:
            fetch_popular_articles(api_url, client=client)

    json_loads.assert_called_once()

    message = str(exc_info.value)
    assert message == "Invalid JSON response from https://example.com/api"
    assert isinstance(exc_info.value.__cause__, RecursionError)
    assert "secret" not in message
    assert "token=abc" not in message


# spectra-scenario: fetch-popular-articles / Credential-bearing API URL omitted from invalid JSON errors
def test_fetch_popular_articles_invalid_json_redacts_api_url_credentials() -> None:
    """Verify invalid JSON errors omit URL credentials, query, and fragment."""
    api_url = "https://user:secret@example.com/api?token=abc#section"
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text="{not valid json")
    )

    with _mock_client(transport) as client:
        with pytest.raises(PopularApiError) as exc_info:
            fetch_popular_articles(api_url, client=client)

    message = str(exc_info.value)
    assert "https://example.com/api" in message
    assert "user" not in message
    assert "secret" not in message
    assert "token=abc" not in message
    assert "section" not in message


# spectra-scenario: fetch-popular-articles / Credential-bearing API URL omitted from invalid JSON errors
@pytest.mark.parametrize(
    ("api_url", "expected"),
    [
        ("https://user:secret@example.com:bad/api?token=abc", "<redacted URL>"),
        (
            "https://user:secret@[2001:db8::1]:8443/api?token=abc",
            "https://[2001:db8::1]:8443/api",
        ),
    ],
)
def test_sanitize_url_for_error_handles_invalid_authority_and_ipv6(
    api_url: str, expected: str
) -> None:
    """Verify invalid URL authorities fail closed and IPv6 URLs stay valid."""
    sanitized_url = _sanitize_url_for_error(api_url)

    assert sanitized_url == expected
    assert "secret" not in sanitized_url
    assert "token=abc" not in sanitized_url


# spectra-scenario: fetch-popular-articles / Control characters in non-200 API fields are escaped
def test_fetch_popular_articles_escapes_non_200_error_control_characters() -> None:
    """Verify remote error fields cannot inject literal line breaks in errors."""
    body = {"code": "ERR\nFAKE", "message": "bad\r\nline"}
    transport = httpx.MockTransport(lambda request: httpx.Response(502, json=body))

    with _mock_client(transport) as client:
        with pytest.raises(PopularApiError) as exc_info:
            fetch_popular_articles(client=client)

    message = str(exc_info.value)
    assert r"'ERR\nFAKE'" in message
    assert r"'bad\r\nline'" in message
    assert "\n" not in message
    assert "\r" not in message


# spectra-scenario: fetch-popular-articles / Business error code on HTTP 200 or malformed JSON payload
@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: httpx.Response(200, text="{not valid json"),
        lambda: httpx.Response(200, json=["unexpected", "list"]),
        lambda: httpx.Response(
            200,
            json={"code": "INTERNAL_SERVER_ERROR", "message": "Failed", "data": None},
        ),
        lambda: httpx.Response(200, json={"code": "SUCCESS", "data": None}),
        lambda: httpx.Response(
            200, json={"code": "SUCCESS", "data": {"month": "not-a-list"}}
        ),
    ],
)
def test_fetch_popular_articles_invalid_200_payload_raises_popular_api_error(
    response_factory,
) -> None:
    """Verify invalid JSON, non-SUCCESS code, or unexpected structure raises PopularApiError."""
    transport = httpx.MockTransport(lambda request: response_factory())
    with _mock_client(transport) as client:
        with pytest.raises(PopularApiError):
            fetch_popular_articles(client=client)


# spectra-scenario: fetch-popular-articles / Connection failure or timeout
@pytest.mark.parametrize(
    "exc_factory",
    [
        lambda req: httpx.ConnectError("connection failed", request=req),
        lambda req: httpx.ReadTimeout("timed out", request=req),
    ],
)
def test_fetch_popular_articles_transport_errors_propagate(exc_factory) -> None:
    """Verify connection failures and timeouts propagate as httpx.RequestError."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_factory(request)

    with _mock_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.RequestError):
            fetch_popular_articles(client=client)
