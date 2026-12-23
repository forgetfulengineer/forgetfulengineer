# ruff: noqa: E501
from datetime import date

import pytest
from pydantic import ValidationError

from github_profile.models.article import Article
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
