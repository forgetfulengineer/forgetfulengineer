# ruff: noqa: E501
from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from github_profile.models.article import Article

SAMPLE_COVER = (
    "https://forgetfulengineer.github.io/gallery/covers/php-runtime-sapi.webp"
)


# spectra-scenario: fetch-latest-articles / Normalize timezone-aware published timestamps to UTC date
# spectra-scenario: fetch-latest-articles / Normalize timezone-aware published timestamps to UTC date / Timezone normalization to UTC date
@pytest.mark.parametrize(
    ("raw_published", "expected"),
    [
        ("2026-11-23T11:04:22.000Z", date(2026, 11, 23)),
        ("2026-11-23T19:04:22+08:00", date(2026, 11, 23)),
        ("2026-11-23T01:00:00+08:00", date(2026, 11, 22)),
        (
            datetime(2026, 11, 23, 1, 0, 0, tzinfo=timezone(timedelta(hours=8))),
            date(2026, 11, 22),
        ),
        (
            datetime(2026, 11, 23, 11, 4, 22, tzinfo=UTC),
            date(2026, 11, 23),
        ),
        (date(2026, 11, 23), date(2026, 11, 23)),
        ("2026-11-23", date(2026, 11, 23)),
    ],
)
def test_article_normalizes_published_to_utc_date(
    raw_published: str | datetime | date,
    expected: date,
) -> None:
    """Verify aware timestamps convert to UTC before extracting the calendar date."""
    article = Article(
        title="Sample Article",
        url="https://forgetfulengineer.github.io/Backend/PHP/php-runtime-sapi/",
        cover=SAMPLE_COVER,
        published=raw_published,
    )

    assert article.published == expected
    assert type(article.published) is date


# spectra-scenario: fetch-latest-articles / Missing optional categories and tags
def test_article_defaults_optional_lists_and_excludes_unused_fields() -> None:
    """Verify categories/tags default to empty lists and unused fields are absent."""
    article = Article(
        title="Sample Article",
        url="https://forgetfulengineer.github.io/AI/ai-agent-skills-guide/",
        cover=SAMPLE_COVER,
        published=date(2026, 11, 12),
    )

    assert article.categories == []
    assert article.tags == []
    assert "updated" not in Article.model_fields
    assert "summary" not in Article.model_fields
    assert "author" not in Article.model_fields


# spectra-scenario: fetch-latest-articles / Missing or invalid required fields
@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "title": "   ",
            "url": "https://forgetfulengineer.github.io/post/",
            "cover": SAMPLE_COVER,
            "published": "2026-11-23T11:04:22Z",
        },
        {
            "title": "Valid Title",
            "url": "not-a-valid-url",
            "cover": SAMPLE_COVER,
            "published": "2026-11-23T11:04:22Z",
        },
        {
            "title": "Valid Title",
            "url": "https://forgetfulengineer.github.io/post/",
            "published": "2026-11-23T11:04:22Z",
        },
        {
            "title": "Valid Title",
            "url": "https://forgetfulengineer.github.io/post/",
            "cover": "not-a-valid-cover",
            "published": "2026-11-23T11:04:22Z",
        },
        {
            "title": "Valid Title",
            "url": "https://forgetfulengineer.github.io/post/",
            "cover": SAMPLE_COVER,
            "published": "invalid-date",
        },
    ],
)
def test_article_rejects_invalid_required_fields(kwargs: dict[str, object]) -> None:
    """Verify blank title, invalid URL/cover, or invalid published fails validation."""
    with pytest.raises(ValidationError):
        Article(**kwargs)  # type: ignore[arg-type]
