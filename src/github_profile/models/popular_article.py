from pydantic import BaseModel, Field, field_validator


class PopularArticle(BaseModel):
    """Normalized monthly popular article ranking entry."""

    path: str = Field(min_length=1)
    rank: int = Field(ge=1)

    @field_validator("path", mode="before")
    @classmethod
    def _strip_path(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value
