"""Algolia Search API integration for popular article metadata."""

import html
import logging
import math
import os
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from pydantic import ValidationError

from github_profile.fetchers.popular import normalize_popular_path
from github_profile.models.article import Article

ALGOLIA_APP_ID = "7ZUL91XZER"
ALGOLIA_INDEX_NAME = "Forgetful engineer"
ALGOLIA_ENDPOINT = f"https://{ALGOLIA_APP_ID}-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_ATTRIBUTES = [
    "title",
    "permalink",
    "slug",
    "categories",
    "tags",
    "cover",
    "date",
]
MAX_QUERIES_PER_REQUEST = 50
MAX_ATTEMPTS = 3
SITE_BASE_URL = "https://forgetfulengineer.github.io/"
logger = logging.getLogger(__name__)


class AlgoliaIntegrationError(RuntimeError):
    """Raised when Algolia cannot provide a valid batch response."""


class AlgoliaConfigurationError(AlgoliaIntegrationError):
    """Raised when required runtime Algolia configuration is missing or invalid."""


def _build_operation(path: str) -> dict[str, Any]:
    normalized = normalize_popular_path(path)
    if normalized is None:
        raise ValueError(f"Invalid article path: {path!r}")
    slug = urlsplit(normalized).path.strip("/").split("/")[-1]
    return {
        "indexName": ALGOLIA_INDEX_NAME,
        "query": slug,
        "hitsPerPage": 5,
        "restrictSearchableAttributes": ["slug"],
        "attributesToRetrieve": ALGOLIA_ATTRIBUTES,
    }


def _search_batch(
    operations: list[dict[str, Any]],
    *,
    client: httpx.Client,
    api_key: str,
    timeout: float,
) -> list[list[dict[str, Any]]]:
    headers = {
        "X-Algolia-Application-Id": ALGOLIA_APP_ID,
        "X-Algolia-API-Key": api_key,
        "Content-Type": "application/json",
    }
    response: httpx.Response | None = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            response = client.post(
                ALGOLIA_ENDPOINT,
                headers=headers,
                json={"requests": operations},
                timeout=timeout,
            )
        except (
            httpx.TimeoutException,
            httpx.NetworkError,
            httpx.RemoteProtocolError,
        ) as exc:
            if attempt + 1 == MAX_ATTEMPTS:
                raise AlgoliaIntegrationError(
                    "Algolia request failed after bounded retries"
                ) from exc
            time.sleep(0.1 * (2**attempt))
            continue

        if response.status_code == 429 or 500 <= response.status_code <= 599:
            if attempt + 1 < MAX_ATTEMPTS:
                delay = _retry_after_seconds(response.headers.get("Retry-After"))
                time.sleep(delay if delay is not None else 0.1 * (2**attempt))
                continue
            raise AlgoliaIntegrationError(
                f"Algolia transient HTTP error after {MAX_ATTEMPTS} attempts "
                f"(status={response.status_code})"
            )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AlgoliaIntegrationError(
                f"Algolia request failed with HTTP {response.status_code}"
            ) from exc
        break

    if response is None:
        raise AlgoliaIntegrationError("Algolia request failed without a response")
    try:
        payload = response.json()
    except (ValueError, RecursionError) as exc:
        raise AlgoliaIntegrationError("Algolia returned invalid JSON") from exc
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list) or len(results) != len(operations):
        raise AlgoliaIntegrationError("Algolia returned an invalid results list")
    mapped: list[list[dict[str, Any]]] = []
    for result in results:
        hits = result.get("hits") if isinstance(result, dict) else None
        if not isinstance(hits, list) or not all(isinstance(hit, dict) for hit in hits):
            raise AlgoliaIntegrationError("Algolia returned an invalid hits list")
        mapped.append(hits)
    return mapped


def _retry_after_seconds(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        delay = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=UTC)
            delay = (retry_at - datetime.now(UTC)).total_seconds()
        except TypeError, ValueError, OverflowError:
            return None
    if not math.isfinite(delay):
        return None
    return max(delay, 0.0)


def _search_records(
    paths: list[str], *, client: httpx.Client, timeout: float
) -> list[list[dict[str, Any]]]:
    if not paths:
        return []
    api_key = os.environ.get("ALGOLIA_SEARCH_API_KEY", "").strip()
    if not api_key:
        raise AlgoliaConfigurationError(
            "ALGOLIA_SEARCH_API_KEY must be set and non-empty"
        )
    operations = [_build_operation(path) for path in paths]
    records: list[list[dict[str, Any]]] = []
    for start in range(0, len(operations), MAX_QUERIES_PER_REQUEST):
        batch = operations[start : start + MAX_QUERIES_PER_REQUEST]
        records.extend(
            _search_batch(batch, client=client, api_key=api_key, timeout=timeout)
        )
    return records


def search_algolia_records(
    paths: list[str],
    *,
    transport: httpx.BaseTransport | None = None,
    timeout: float = 10.0,
) -> list[list[dict[str, Any]]]:
    """Search one slug-scoped operation per path and preserve input mapping order."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise AlgoliaConfigurationError("timeout must be a positive finite value")
    if not paths:
        return []
    with httpx.Client(timeout=timeout, transport=transport) as managed_client:
        return _search_records(paths, client=managed_client, timeout=timeout)


def resolve_algolia_record(
    popular_path: str, hits: list[dict[str, Any]]
) -> Article | None:
    """Return an Article only for one slug and case-sensitive path exact match."""
    normalized_path = normalize_popular_path(popular_path)
    if normalized_path is None:
        return None
    expected_slug = normalized_path.rstrip("/").rsplit("/", maxsplit=1)[-1]
    site_origin = urlsplit(SITE_BASE_URL)
    exact_hits: list[dict[str, Any]] = []
    for hit in hits:
        if hit.get("slug") != expected_slug:
            continue
        permalink = hit.get("permalink")
        if not isinstance(permalink, str):
            continue
        try:
            permalink_url = urlsplit(permalink)
            parsed_permalink_port = permalink_url.port
            parsed_site_port = site_origin.port
            permalink_port = (
                443 if parsed_permalink_port is None else parsed_permalink_port
            )
            site_port = 443 if parsed_site_port is None else parsed_site_port
            if (
                permalink_url.scheme.lower() != "https"
                or permalink_url.username is not None
                or permalink_url.password is not None
                or permalink_url.hostname is None
                or permalink_url.hostname.lower() != site_origin.hostname
                or permalink_port != site_port
            ):
                continue
            permalink_path = normalize_popular_path(permalink_url.path)
        except ValueError:
            continue
        if permalink_path == normalized_path:
            exact_hits.append(hit)

    if len(exact_hits) != 1:
        if len(exact_hits) > 1:
            logger.warning(
                "Algolia returned multiple exact records for %s", normalized_path
            )
        return None

    record = exact_hits[0]
    raw_date = record.get("date")
    if isinstance(raw_date, bool) or not isinstance(raw_date, (int, float)):
        return None
    try:
        published = datetime.fromtimestamp(raw_date, tz=UTC).date()
        cover = record.get("cover")
        if not isinstance(cover, str) or not cover.strip():
            return None
        return Article(
            title=html.unescape(record.get("title", "")),
            url=record["permalink"],
            cover=urljoin(SITE_BASE_URL, cover),
            published=published,
            categories=record.get("categories") or [],
            tags=record.get("tags") or [],
        )
    except KeyError, OverflowError, OSError, TypeError, ValueError, ValidationError:
        return None
