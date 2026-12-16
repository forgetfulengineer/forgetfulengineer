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

    @field_validator("path", mode="after")
    @classmethod
    def _validate_canonical_path(cls, value: str) -> str:
        if (
            len(value) <= 2
            or not value.startswith("/")
            or not value.endswith("/")
            or "//" in value
            or "?" in value
            or "#" in value
            or any(character.isspace() for character in value)
        ):
            raise ValueError("path must use canonical '/<segments>/' format")

        segments = value[1:-1].split("/")
        if any(segment in {"", ".", ".."} for segment in segments):
            raise ValueError(
                "path segments must be non-empty and cannot be '.' or '..'"
            )

        return value
