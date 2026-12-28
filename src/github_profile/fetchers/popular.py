import json
import logging
import math
from contextlib import closing
from urllib.parse import unquote, urlsplit, urlunsplit

import httpx

from github_profile.models.popular_article import PopularArticle

DEFAULT_POPULAR_API_URL = (
    "https://forgetfulengineer-ga-data.netlify.app/api/popular-posts"
)
MAX_POPULAR_RESPONSE_BYTES = 1 * 1024 * 1024
POPULAR_RESPONSE_CHUNK_BYTES = 64 * 1024

logger = logging.getLogger(__name__)


class PopularApiError(ValueError):
    """Raised when the Popular API returns an error or unexpected payload."""


def _sanitize_url_for_error(url: str) -> str:
    """Return an endpoint URL without userinfo, query parameters, or fragment."""
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return "<redacted URL>"

    if not parsed.scheme or not hostname:
        return "<redacted URL>"

    authority = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None:
        authority = f"{authority}:{port}"

    return urlunsplit((parsed.scheme, authority, parsed.path, "", ""))


def normalize_popular_path(raw_path: object) -> str | None:
    """Normalize a Popular API article path into canonical ``/<segments>/`` form."""
    if not isinstance(raw_path, str):
        return None

    text = raw_path.strip()
    if not text:
        return None

    decoded_raw = unquote(text).strip()
    try:
        parsed = urlsplit(text)
        decoded_parsed = urlsplit(decoded_raw)
    except ValueError:
        return None

    if (
        parsed.scheme
        or decoded_parsed.scheme
        or parsed.netloc
        or decoded_parsed.netloc
        or text.startswith("//")
        or decoded_raw.startswith("//")
    ):
        return None

    decoded_path = unquote(parsed.path)
    segments = [segment for segment in decoded_path.split("/") if segment]
    if not segments or any(
        segment in {".", ".."} or any(character.isspace() for character in segment)
        for segment in segments
    ):
        return None

    safe_segments = [
        segment.replace("%", "%25").replace("?", "%3F").replace("#", "%23")
        for segment in segments
    ]
    return f"/{'/'.join(safe_segments)}/"


def _build_api_error_message(status_code: int, response_body: bytearray) -> str:
    """Build a descriptive error message from a non-200 Popular API response."""
    base = f"HTTP {status_code}"
    try:
        payload = json.loads(response_body)
    except ValueError, RecursionError:
        return base

    if not isinstance(payload, dict):
        return base

    parts = [base]
    code = payload.get("code")
    if isinstance(code, str) and code.strip():
        parts.append(f"code={code.strip()!r}")
    message = payload.get("message")
    if isinstance(message, str) and message.strip():
        parts.append(f"message={message.strip()!r}")
    return " ".join(parts)


def _read_bounded_response_body(response: httpx.Response) -> bytearray:
    """Read raw Popular API bytes without exceeding the response body limit."""
    content_encoding = response.headers.get("Content-Encoding")
    if content_encoding is not None and content_encoding.strip().lower() != "identity":
        raise PopularApiError(
            "Popular API response uses unsupported Content-Encoding: "
            f"{content_encoding!r}"
        )

    content_length = response.headers.get("Content-Length")
    if content_length is not None:
        normalized_content_length = content_length.strip()
        if normalized_content_length.isascii() and normalized_content_length.isdigit():
            normalized_content_length = normalized_content_length.lstrip("0") or "0"
            maximum_length = str(MAX_POPULAR_RESPONSE_BYTES)
            exceeds_limit = len(normalized_content_length) > len(maximum_length) or (
                len(normalized_content_length) == len(maximum_length)
                and normalized_content_length > maximum_length
            )
            if exceeds_limit:
                raise PopularApiError(
                    "Popular API response exceeds size limit of "
                    f"{MAX_POPULAR_RESPONSE_BYTES} bytes"
                )

    body = bytearray()
    for chunk in response.iter_raw(chunk_size=POPULAR_RESPONSE_CHUNK_BYTES):
        if len(body) + len(chunk) > MAX_POPULAR_RESPONSE_BYTES:
            raise PopularApiError(
                "Popular API response exceeds size limit of "
                f"{MAX_POPULAR_RESPONSE_BYTES} bytes"
            )
        body.extend(chunk)

    return body


def _fetch_and_build_popular_articles(
    api_url: str,
    *,
    client: httpx.Client,
    limit: int,
) -> list[PopularArticle]:
    """Fetch Popular API data, validate response, normalize paths, and rank."""
    request = client.build_request(
        "GET",
        api_url,
        headers={"Accept-Encoding": "identity"},
    )
    redirect_count = 0

    while True:
        with closing(
            client.send(request, stream=True, follow_redirects=False)
        ) as response:
            response_body = _read_bounded_response_body(response)
            next_request = response.next_request

            if next_request is not None:
                if redirect_count >= client.max_redirects:
                    raise httpx.TooManyRedirects(
                        "Exceeded maximum allowed redirects.",
                        request=next_request,
                    )

                next_request.headers["Accept-Encoding"] = "identity"
                redirect_count += 1
            else:
                if response.status_code != 200:
                    error_message = _build_api_error_message(
                        response.status_code,
                        response_body,
                    )
                    raise PopularApiError(
                        f"Popular API request failed ({error_message})"
                    )

                try:
                    payload = json.loads(response_body)
                except (ValueError, RecursionError) as exc:
                    safe_url = _sanitize_url_for_error(api_url)
                    raise PopularApiError(
                        f"Invalid JSON response from {safe_url}"
                    ) from exc
                break

        request = next_request

    if not isinstance(payload, dict):
        raise PopularApiError("Unexpected Popular API response type: expected object")

    code = payload.get("code")
    if code != "SUCCESS":
        message = payload.get("message")
        detail = f"code={code!r}"
        if isinstance(message, str) and message.strip():
            detail = f"{detail} message={message.strip()!r}"
        raise PopularApiError(f"Popular API returned non-success status ({detail})")

    data = payload.get("data")
    if not isinstance(data, dict):
        raise PopularApiError("Popular API response missing object 'data'")

    month_items = data.get("month")
    if not isinstance(month_items, list):
        raise PopularApiError("Popular API response missing list 'data.month'")

    results: list[PopularArticle] = []
    seen_paths: set[str] = set()
    for item in month_items:
        if not isinstance(item, dict):
            logger.warning("Skipping non-object Popular API month entry: %r", item)
            continue

        raw_path = item.get("path")
        normalized_path = normalize_popular_path(raw_path)
        if normalized_path is None:
            logger.warning("Skipping invalid Popular API path: %r", raw_path)
            continue

        if normalized_path in seen_paths:
            continue
        seen_paths.add(normalized_path)

        results.append(PopularArticle(path=normalized_path, rank=len(results) + 1))
        if len(results) >= limit:
            break

    return results


def fetch_popular_articles(
    api_url: str = DEFAULT_POPULAR_API_URL,
    *,
    client: httpx.Client | None = None,
    limit: int = 5,
    timeout: float = 10.0,
) -> list[PopularArticle]:
    """Fetch, validate, normalize, and deduplicate monthly popular articles."""
    if limit <= 0:
        raise ValueError("limit must be greater than 0")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite value")

    if client is not None:
        return _fetch_and_build_popular_articles(api_url, client=client, limit=limit)

    with httpx.Client(timeout=timeout) as managed_client:
        return _fetch_and_build_popular_articles(
            api_url, client=managed_client, limit=limit
        )
