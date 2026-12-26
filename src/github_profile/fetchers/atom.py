import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse, urlsplit

import feedparser
import httpx
from pydantic import HttpUrl, ValidationError

from github_profile.fetchers.popular import normalize_popular_path
from github_profile.models.article import Article

DEFAULT_ATOM_FEED_URL = "https://forgetfulengineer.github.io/atom.xml"
COVER_BASE_URL = "https://forgetfulengineer.github.io/gallery/covers/"
FALLBACK_COVER_URL = "https://forgetfulengineer.github.io/img/og_image.png"
DEFAULT_COVER_MAX_ATTEMPTS = 3

logger = logging.getLogger(__name__)


class FeedParseError(ValueError):
    """Raised when the fetched payload is not a valid Atom/RSS feed."""


@dataclass(frozen=True, slots=True)
class _ParsedEntry:
    """Validated intermediate entry keeping full UTC datetime for sorting."""

    title: str
    url: HttpUrl
    published_at: datetime
    categories: list[str]
    tags: list[str]


def _parse_published(entry: feedparser.FeedParserDict) -> datetime | None:
    """Extract and normalize an entry's published timestamp to UTC naive datetime."""
    raw_published = entry.get("published")
    if isinstance(raw_published, str) and raw_published.strip():
        try:
            dt = datetime.fromisoformat(raw_published.strip())
        except ValueError:
            pass
        else:
            if dt.tzinfo is not None:
                return dt.astimezone(UTC).replace(tzinfo=None)
            return dt

    parsed_time = entry.get("published_parsed")
    if parsed_time is not None:
        return datetime(*parsed_time[:6], tzinfo=UTC).replace(tzinfo=None)

    return None


def _extract_categories_and_tags(
    entry: feedparser.FeedParserDict,
) -> tuple[list[str], list[str]]:
    """Classify entry tags/categories by scheme path, ignoring unknown schemes."""
    categories: list[str] = []
    tags: list[str] = []
    seen_categories: set[str] = set()
    seen_tags: set[str] = set()

    for item in entry.get("tags") or []:
        term = item.get("term")
        scheme = item.get("scheme")
        if not isinstance(term, str) or not isinstance(scheme, str):
            continue
        term = term.strip()
        if not term:
            continue

        try:
            path = urlparse(scheme).path
        except ValueError as exc:
            logger.warning("Skipping category with invalid scheme %r: %s", scheme, exc)
            continue
        if "/categories/" in path:
            if term not in seen_categories:
                seen_categories.add(term)
                categories.append(term)
        elif "/tags/" in path:
            if term not in seen_tags:
                seen_tags.add(term)
                tags.append(term)

    return categories, tags


def _parse_entry(entry: feedparser.FeedParserDict) -> _ParsedEntry | None:
    """Validate and convert a feedparser entry into an intermediate _ParsedEntry."""
    published_at = _parse_published(entry)
    if published_at is None:
        logger.warning(
            "Skipping entry without valid published timestamp: %s", entry.get("link")
        )
        return None

    categories, tags = _extract_categories_and_tags(entry)
    try:
        draft = Article(
            title=entry.get("title", ""),
            url=entry.get("link", ""),
            cover=FALLBACK_COVER_URL,
            published=published_at,
            categories=categories,
            tags=tags,
        )
    except ValidationError as exc:
        logger.warning(
            "Skipping invalid article entry (%s): %s", entry.get("link"), exc
        )
        return None

    return _ParsedEntry(
        title=draft.title,
        url=draft.url,
        published_at=published_at,
        categories=draft.categories,
        tags=draft.tags,
    )


def _check_cover_status(client: httpx.Client, cover_url: str) -> int:
    """Check cover URL availability via HEAD, falling back to streaming GET on 405."""
    response = client.head(cover_url, follow_redirects=True)
    if response.status_code != 405:
        return response.status_code

    with client.stream("GET", cover_url, follow_redirects=True) as get_response:
        return get_response.status_code


def _resolve_cover_url(
    article_url: str,
    *,
    client: httpx.Client,
    max_attempts: int = DEFAULT_COVER_MAX_ATTEMPTS,
) -> str:
    """Derive cover URL from slug and verify availability with bounded retries."""
    slug = urlparse(article_url).path.rstrip("/").split("/")[-1]
    if not slug:
        return FALLBACK_COVER_URL

    candidate_url = f"{COVER_BASE_URL}{slug}.webp"
    for attempt in range(max_attempts):
        try:
            status_code = _check_cover_status(client, candidate_url)
        except httpx.RequestError as exc:
            logger.warning(
                "Cover check failed (%d/%d) for %s: %s",
                attempt + 1,
                max_attempts,
                candidate_url,
                exc,
            )
            continue

        if 200 <= status_code < 300:
            return candidate_url
        if status_code in (404, 410) or (
            400 <= status_code < 500 and status_code != 429
        ):
            return FALLBACK_COVER_URL
        logger.warning(
            "Cover check returned HTTP %d (%d/%d) for %s",
            status_code,
            attempt + 1,
            max_attempts,
            candidate_url,
        )

    return FALLBACK_COVER_URL


def _build_feed_response_headers(response: httpx.Response) -> dict[str, str]:
    """Build normalized response headers with an absolute content-location base URI."""
    headers: dict[str, str] = {}
    content_type = response.headers.get("content-type", "").strip()
    headers["content-type"] = content_type or "application/xml"

    final_url = str(response.url)
    raw_content_location = response.headers.get("content-location", "").strip()
    headers["content-location"] = (
        urljoin(final_url, raw_content_location) if raw_content_location else final_url
    )
    return headers


def _fetch_and_build_articles(
    feed_url: str,
    *,
    client: httpx.Client,
    limit: int,
) -> list[Article]:
    """Fetch Atom XML, sort/deduplicate entries, and resolve covers for top entries."""
    response = client.get(feed_url, follow_redirects=True)
    response.raise_for_status()
    parsed = feedparser.parse(
        response.content,
        response_headers=_build_feed_response_headers(response),
    )

    entries: list[_ParsedEntry] = []
    for raw_entry in parsed.entries:
        parsed_entry = _parse_entry(raw_entry)
        if parsed_entry is not None:
            entries.append(parsed_entry)

    is_non_xml_content_type = isinstance(
        parsed.get("bozo_exception"), feedparser.NonXMLContentType
    )
    has_parse_error = (parsed.bozo and not is_non_xml_content_type) or not parsed.get(
        "version"
    )
    if has_parse_error and not entries:
        raise FeedParseError(
            f"Failed to parse Atom feed from {feed_url}: {parsed.get('bozo_exception')}"
        )

    entries.sort(key=lambda item: item.published_at, reverse=True)

    selected: list[_ParsedEntry] = []
    seen_urls: set[str] = set()
    for entry in entries:
        url_key = str(entry.url)
        if url_key in seen_urls:
            continue
        seen_urls.add(url_key)
        selected.append(entry)
        if len(selected) >= limit:
            break

    return [
        Article(
            title=entry.title,
            url=entry.url,
            cover=_resolve_cover_url(str(entry.url), client=client),
            published=entry.published_at.date(),
            categories=entry.categories,
            tags=entry.tags,
        )
        for entry in selected
    ]


def _fetch_articles_by_paths(
    feed_url: str,
    paths: set[str],
    *,
    client: httpx.Client,
) -> list[Article]:
    """Build Articles for exact requested paths found anywhere in the feed."""
    if not paths:
        return []

    response = client.get(feed_url, follow_redirects=True)
    response.raise_for_status()
    parsed = feedparser.parse(
        response.content,
        response_headers=_build_feed_response_headers(response),
    )
    entries: dict[str, _ParsedEntry] = {}
    for raw_entry in parsed.entries:
        entry = _parse_entry(raw_entry)
        if entry is None:
            continue
        canonical_path = normalize_popular_path(urlsplit(str(entry.url)).path)
        if canonical_path is None or canonical_path not in paths:
            continue
        existing = entries.get(canonical_path)
        if existing is None or entry.published_at > existing.published_at:
            entries[canonical_path] = entry

    is_non_xml_content_type = isinstance(
        parsed.get("bozo_exception"), feedparser.NonXMLContentType
    )
    has_parse_error = (parsed.bozo and not is_non_xml_content_type) or not parsed.get(
        "version"
    )
    if has_parse_error and not parsed.entries:
        raise FeedParseError(
            f"Failed to parse Atom feed from {feed_url}: {parsed.get('bozo_exception')}"
        )

    return [
        Article(
            title=entry.title,
            url=entry.url,
            cover=_resolve_cover_url(str(entry.url), client=client),
            published=entry.published_at.date(),
            categories=entry.categories,
            tags=entry.tags,
        )
        for entry in entries.values()
    ]


def fetch_articles_by_paths(
    paths: list[str],
    feed_url: str = DEFAULT_ATOM_FEED_URL,
    *,
    client: httpx.Client | None = None,
    timeout: float = 10.0,
) -> list[Article]:
    """Fetch full Atom Feed and return Articles for requested exact URL paths."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite value")
    normalized_paths = {
        canonical_path
        for raw_path in paths
        if (canonical_path := normalize_popular_path(raw_path)) is not None
    }
    if client is not None:
        return _fetch_articles_by_paths(feed_url, normalized_paths, client=client)
    with httpx.Client(timeout=timeout) as managed_client:
        return _fetch_articles_by_paths(
            feed_url, normalized_paths, client=managed_client
        )


def fetch_latest_articles(
    feed_url: str = DEFAULT_ATOM_FEED_URL,
    *,
    client: httpx.Client | None = None,
    limit: int = 5,
    timeout: float = 10.0,
) -> list[Article]:
    """Fetch, parse, normalize, validate, and return the latest articles."""
    if limit <= 0:
        raise ValueError("limit must be greater than 0")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite value")

    if client is not None:
        return _fetch_and_build_articles(feed_url, client=client, limit=limit)

    with httpx.Client(timeout=timeout) as managed_client:
        return _fetch_and_build_articles(feed_url, client=managed_client, limit=limit)
