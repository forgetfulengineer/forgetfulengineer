import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlparse, urlsplit

import feedparser
import httpx
from pydantic import HttpUrl, ValidationError

from github_profile.fetchers.popular import (
    _sanitize_url_for_error,
    normalize_popular_path,
)
from github_profile.models.article import Article

DEFAULT_ATOM_FEED_URL = "https://forgetfulengineer.github.io/atom.xml"
COVER_BASE_URL = "https://forgetfulengineer.github.io/gallery/covers/"
FALLBACK_COVER_URL = "https://forgetfulengineer.github.io/img/og_image.png"
DEFAULT_COVER_MAX_ATTEMPTS = 3

logger = logging.getLogger(__name__)


class FeedParseError(ValueError):
    """Raised when the fetched payload is not a valid Atom/RSS feed."""


@dataclass(frozen=True, slots=True)
class ParsedAtomEntry:
    """Validated Atom entry keeping full UTC naive datetime for downstream sorting."""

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


def _parse_entry(entry: feedparser.FeedParserDict) -> ParsedAtomEntry | None:
    """Validate and convert a feedparser entry into a ParsedAtomEntry."""
    published_at = _parse_published(entry)
    if published_at is None:
        raw_link = entry.get("link")
        safe_link = (
            _sanitize_url_for_error(raw_link)
            if isinstance(raw_link, str) and raw_link.strip()
            else raw_link
        )
        logger.warning(
            "Skipping entry without valid published timestamp: %s", safe_link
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
        raw_link = entry.get("link")
        safe_link = (
            _sanitize_url_for_error(raw_link)
            if isinstance(raw_link, str) and raw_link.strip()
            else raw_link
        )
        error_summary = "; ".join(
            f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
            for err in exc.errors()
        )
        logger.warning(
            "Skipping invalid article entry (%s): %s", safe_link, error_summary
        )
        return None

    return ParsedAtomEntry(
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


def resolve_cover_url(
    article_url: str,
    *,
    client: httpx.Client,
    max_attempts: int = DEFAULT_COVER_MAX_ATTEMPTS,
) -> str:
    """Derive cover URL from slug and verify availability with bounded retries."""
    try:
        path = urlparse(article_url).path
    except ValueError:
        return FALLBACK_COVER_URL

    slug = path.rstrip("/").split("/")[-1]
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


def _fetch_parsed_feed(
    feed_url: str,
    *,
    client: httpx.Client,
) -> feedparser.FeedParserDict:
    """Fetch and parse a feed, rejecting incomplete or malformed payloads."""
    response = client.get(feed_url, follow_redirects=True)
    response.raise_for_status()
    parsed = feedparser.parse(
        response.content,
        response_headers=_build_feed_response_headers(response),
    )

    is_non_xml_content_type = isinstance(
        parsed.get("bozo_exception"), feedparser.NonXMLContentType
    )
    has_parse_error = (parsed.bozo and not is_non_xml_content_type) or not parsed.get(
        "version"
    )
    if has_parse_error:
        safe_url = _sanitize_url_for_error(feed_url)
        raise FeedParseError(
            f"Failed to parse Atom feed from {safe_url}: {parsed.get('bozo_exception')}"
        )

    return parsed


def _fetch_atom_entries(
    feed_url: str,
    *,
    client: httpx.Client,
) -> dict[str, ParsedAtomEntry]:
    """Fetch Atom XML once and build a deduplicated canonical-path entry map."""
    parsed = _fetch_parsed_feed(feed_url, client=client)
    entries: dict[str, ParsedAtomEntry] = {}
    for raw_entry in parsed.entries:
        entry = _parse_entry(raw_entry)
        if entry is None:
            continue
        canonical_path = normalize_popular_path(urlsplit(str(entry.url)).path)
        if canonical_path is None:
            logger.warning(
                "Skipping entry with non-normalizable URL path: %s",
                _sanitize_url_for_error(str(entry.url)),
            )
            continue
        existing = entries.get(canonical_path)
        if existing is None or entry.published_at > existing.published_at:
            entries[canonical_path] = entry
    return entries


def fetch_atom_entries(
    feed_url: str = DEFAULT_ATOM_FEED_URL,
    *,
    client: httpx.Client | None = None,
    timeout: float = 10.0,
) -> dict[str, ParsedAtomEntry]:
    """Fetch and parse the Atom feed once into a canonical-path map."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite value")

    if client is not None:
        return _fetch_atom_entries(feed_url, client=client)

    with httpx.Client(timeout=timeout) as managed_client:
        return _fetch_atom_entries(feed_url, client=managed_client)
