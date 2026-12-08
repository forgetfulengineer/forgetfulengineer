from datetime import UTC, date, datetime

from pydantic import BaseModel, Field, HttpUrl, field_validator


class Article(BaseModel):
    """Normalized article metadata extracted from external feeds."""

    title: str = Field(min_length=1)
    url: HttpUrl
    cover: HttpUrl
    published: date
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    @field_validator("title", mode="before")
    @classmethod
    def _strip_title(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("published", mode="before")
    @classmethod
    def _normalize_published_utc_date(cls, value: object) -> object:
        """Convert timezone-aware timestamps to UTC before extracting date."""
        if isinstance(value, datetime):
            if value.tzinfo is not None:
                return value.astimezone(UTC).date()
            return value.date()

        if isinstance(value, date):
            return value

        if isinstance(value, str):
            text = value.strip()
            try:
                dt = datetime.fromisoformat(text)
            except ValueError:
                return value
            if dt.tzinfo is not None:
                return dt.astimezone(UTC).date()
            return dt.date()

        return value
