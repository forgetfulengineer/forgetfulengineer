"""Resolve monthly popular article metadata from Atom first, then Algolia."""

import math
from urllib.parse import urlsplit

import httpx

from github_profile.fetchers.algolia import (
    resolve_algolia_record,
    search_algolia_records,
)
from github_profile.fetchers.atom import fetch_articles_by_paths
from github_profile.fetchers.popular import normalize_popular_path
from github_profile.models.popular_article import PopularArticle
from github_profile.models.popular_article_result import PopularArticleResult


def fetch_popular_article_results(
    popular_articles: list[PopularArticle],
    *,
    feed_url: str | None = None,
    client: httpx.Client | None = None,
    algolia_transport: httpx.BaseTransport | None = None,
    timeout: float = 10.0,
) -> list[PopularArticleResult]:
    """Return ranked resolution results while querying Algolia only for Atom misses."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite value")
    if not popular_articles:
        return []

    paths = [item.path for item in popular_articles]
    canonical_paths = [normalize_popular_path(path) for path in paths]
    if feed_url is None:
        atom_articles = fetch_articles_by_paths(paths, client=client, timeout=timeout)
    else:
        atom_articles = fetch_articles_by_paths(
            paths, feed_url=feed_url, client=client, timeout=timeout
        )
    atom_by_path = {
        canonical_path: article
        for article in atom_articles
        if (canonical_path := normalize_popular_path(urlsplit(str(article.url)).path))
        is not None
    }
    missing = [
        path
        for path in canonical_paths
        if path is not None and path not in atom_by_path
    ]
    algolia_records = search_algolia_records(
        missing,
        transport=algolia_transport,
        timeout=timeout,
    )
    algolia_by_path = {
        path: resolve_algolia_record(path, records)
        for path, records in zip(missing, algolia_records, strict=True)
    }

    results: list[PopularArticleResult] = []
    for item, path in zip(popular_articles, canonical_paths, strict=True):
        article = atom_by_path.get(path) if path is not None else None
        if article is not None:
            source = "atom"
        else:
            article = algolia_by_path.get(path) if path is not None else None
            source = "algolia" if article is not None else "fallback"
        results.append(
            PopularArticleResult.from_popular_article(
                item, article=article, metadata_source=source
            )
        )
    return results
