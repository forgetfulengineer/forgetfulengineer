import logging
from urllib.parse import unquote, urlsplit, urlunsplit

import httpx

from github_profile.models.popular_article import PopularArticle

DEFAULT_POPULAR_API_URL = (
    "https://forgetfulengineer-ga-data.netlify.app/api/popular-posts"
)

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
    if not segments or any(segment in {".", ".."} for segment in segments):
        return None

    safe_segments = [
        segment.replace("?", "%3F").replace("#", "%23") for segment in segments
    ]
    return f"/{'/'.join(safe_segments)}/"


def _build_api_error_message(response: httpx.Response) -> str:
    """Build a descriptive error message from a non-200 Popular API response."""
    base = f"HTTP {response.status_code}"
    try:
        payload = response.json()
    except ValueError:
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


def _fetch_and_build_popular_articles(
    api_url: str,
    *,
    client: httpx.Client,
    limit: int,
) -> list[PopularArticle]:
    """Fetch Popular API data, validate response, normalize paths, and rank."""
    response = client.get(api_url, follow_redirects=True)
    if response.status_code != 200:
        raise PopularApiError(
            f"Popular API request failed ({_build_api_error_message(response)})"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        safe_url = _sanitize_url_for_error(api_url)
        raise PopularApiError(f"Invalid JSON response from {safe_url}") from exc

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
    if timeout <= 0:
        raise ValueError("timeout must be greater than 0")

    if client is not None:
        return _fetch_and_build_popular_articles(api_url, client=client, limit=limit)

    with httpx.Client(timeout=timeout) as managed_client:
        return _fetch_and_build_popular_articles(
            api_url, client=managed_client, limit=limit
        )
