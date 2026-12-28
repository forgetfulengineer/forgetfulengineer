from typing import Literal

from pydantic import BaseModel, Field, model_validator

from github_profile.models.article import Article
from github_profile.models.popular_article import PopularArticle


class PopularArticleResult(BaseModel):
    """Metadata resolution state for one ranked monthly popular path."""

    path: str = Field(min_length=1)
    rank: int = Field(ge=1)
    article: Article | None
    metadata_source: Literal["atom", "algolia", "fallback"]

    @model_validator(mode="after")
    def _validate_metadata_source_consistency(self) -> PopularArticleResult:
        if self.metadata_source == "fallback" and self.article is not None:
            raise ValueError("fallback metadata_source requires article to be None")
        if self.metadata_source in {"atom", "algolia"} and self.article is None:
            raise ValueError(
                f"{self.metadata_source} metadata_source requires a non-None article"
            )
        return self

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
