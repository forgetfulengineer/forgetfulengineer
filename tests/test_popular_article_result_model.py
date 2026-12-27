# ruff: noqa: E501
from datetime import date

import pytest
from pydantic import ValidationError

from github_profile.models.article import Article
from github_profile.models.popular_article import PopularArticle
from github_profile.models.popular_article_result import PopularArticleResult


def _article() -> Article:
    return Article(
        title="Test article",
        url="https://example.com/test/",
        cover="https://example.com/cover.webp",
        published=date(2026, 1, 2),
    )


# spectra-scenario: fetch-popular-articles / Preserve unresolved popular article identity
@pytest.mark.parametrize("source", ["atom", "algolia"])
def test_popular_article_result_accepts_resolved_sources(source: str) -> None:
    result = PopularArticleResult(
        path="/Topic/test/", rank=1, article=_article(), metadata_source=source
    )
    assert result.path == "/Topic/test/"
    assert result.article is not None
    assert result.metadata_source == source
    assert "pageviews" not in result.model_dump()


# spectra-scenario: fetch-popular-articles / Preserve unresolved popular article identity
def test_popular_article_result_preserves_unresolved_path_and_rank() -> None:
    result = PopularArticleResult(
        path="/Topic/unresolved/", rank=4, article=None, metadata_source="fallback"
    )
    assert result.path == "/Topic/unresolved/"
    assert result.rank == 4
    assert result.article is None
    assert result.metadata_source == "fallback"


# spectra-scenario: fetch-popular-articles / Preserve unresolved popular article identity
def test_popular_article_result_rejects_invalid_source() -> None:
    with pytest.raises(ValidationError):
        PopularArticleResult(
            path="/Topic/test/", rank=1, article=_article(), metadata_source="other"
        )


# spectra-scenario: fetch-popular-articles / Reject contradictory article and metadata_source combinations
# spectra-scenario: fetch-popular-articles / Reject contradictory article and metadata_source combinations / Cross-field state consistency cases
@pytest.mark.parametrize(
    ("source", "has_article"),
    [
        ("atom", False),
        ("algolia", False),
        ("fallback", True),
    ],
)
def test_popular_article_result_rejects_contradictory_state(
    source: str, has_article: bool
) -> None:
    article = _article() if has_article else None
    with pytest.raises(ValidationError):
        PopularArticleResult(
            path="/Topic/test/",
            rank=1,
            article=article,
            metadata_source=source,
        )


# spectra-scenario: fetch-popular-articles / Reject contradictory article and metadata_source combinations
# spectra-scenario: fetch-popular-articles / Reject contradictory article and metadata_source combinations / Cross-field state consistency cases
@pytest.mark.parametrize(
    ("source", "has_article"),
    [
        ("atom", False),
        ("algolia", False),
        ("fallback", True),
    ],
)
def test_popular_article_result_from_popular_article_rejects_contradictory_state(
    source: str, has_article: bool
) -> None:
    popular = PopularArticle(path="/Topic/test/", rank=1)
    article = _article() if has_article else None
    with pytest.raises(ValidationError):
        PopularArticleResult.from_popular_article(
            popular,
            article=article,
            metadata_source=source,
        )


# spectra-scenario: fetch-popular-articles / Reject contradictory article and metadata_source combinations / Cross-field state consistency cases
@pytest.mark.parametrize(
    ("source", "has_article"),
    [
        ("atom", True),
        ("algolia", True),
        ("fallback", False),
    ],
)
def test_popular_article_result_from_popular_article_accepts_consistent_state(
    source: str, has_article: bool
) -> None:
    popular = PopularArticle(path="/Topic/test/", rank=1)
    article = _article() if has_article else None
    result = PopularArticleResult.from_popular_article(
        popular,
        article=article,
        metadata_source=source,
    )
    assert result.path == "/Topic/test/"
    assert result.rank == 1
    assert result.metadata_source == source
    assert (result.article is not None) is has_article
