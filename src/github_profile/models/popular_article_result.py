from typing import Literal

from pydantic import BaseModel, Field

from github_profile.models.article import Article
from github_profile.models.popular_article import PopularArticle


class PopularArticleResult(BaseModel):
    """Metadata resolution state for one ranked monthly popular path."""

    path: str = Field(min_length=1)
    rank: int = Field(ge=1)
    article: Article | None
    metadata_source: Literal["atom", "algolia", "fallback"]

    @classmethod
    def from_popular_article(
        cls,
        popular: PopularArticle,
        *,
        article: Article | None,
        metadata_source: Literal["atom", "algolia", "fallback"],
    ) -> PopularArticleResult:
        return cls(
            path=popular.path,
            rank=popular.rank,
            article=article,
            metadata_source=metadata_source,
        )
