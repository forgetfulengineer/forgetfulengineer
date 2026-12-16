# ruff: noqa: E501
import pytest
from pydantic import ValidationError

from github_profile.models.popular_article import PopularArticle


# spectra-scenario: fetch-popular-articles / Valid canonical path and rank
def test_popular_article_valid_instantiation() -> None:
    """Verify PopularArticle accepts valid path and rank without extra metrics."""
    article = PopularArticle(path="/AI/antigravity-ide-conversation-recovery/", rank=1)

    assert article.path == "/AI/antigravity-ide-conversation-recovery/"
    assert article.rank == 1
    assert set(PopularArticle.model_fields) == {"path", "rank"}


# spectra-scenario: fetch-popular-articles / Existing surrounding whitespace is stripped before validation
def test_popular_article_strips_surrounding_path_whitespace() -> None:
    """Verify existing surrounding whitespace normalization remains intact."""
    article = PopularArticle(path="  /AI/post/  ", rank=1)

    assert article.path == "/AI/post/"


# spectra-scenario: fetch-popular-articles / Reject non-canonical path forms
@pytest.mark.parametrize(
    "invalid_path",
    [
        "AI/post",
        "/AI/post",
        "/AI//post/",
        "/AI/post/?q=1",
        "/AI/post/#top",
        "/AI/../secret/",
        "/AI/./post/",
        "/AI/a b/",
        "/",
    ],
)
def test_popular_article_rejects_non_canonical_paths(invalid_path: str) -> None:
    """Verify PopularArticle rejects paths outside canonical form."""
    with pytest.raises(ValidationError):
        PopularArticle(path=invalid_path, rank=1)


# spectra-scenario: fetch-popular-articles / Reject empty path or invalid rank
@pytest.mark.parametrize("invalid_path", ["", "   "])
def test_popular_article_rejects_empty_or_whitespace_path(invalid_path: str) -> None:
    """Verify PopularArticle rejects empty or whitespace-only paths."""
    with pytest.raises(ValidationError):
        PopularArticle(path=invalid_path, rank=1)


# spectra-scenario: fetch-popular-articles / Reject empty path or invalid rank
@pytest.mark.parametrize("invalid_rank", [0, -1])
def test_popular_article_rejects_non_positive_rank(invalid_rank: int) -> None:
    """Verify PopularArticle requires rank >= 1."""
    with pytest.raises(ValidationError):
        PopularArticle(path="/AI/post/", rank=invalid_rank)
