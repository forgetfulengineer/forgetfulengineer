## MODIFIED Requirements

### Requirement: Validate PopularArticle data model
The `PopularArticle` Pydantic model SHALL define `path` (`str`, minimum length `1`) and `rank` (`int`, >= `1`), and SHALL NOT include `pageviews` or `allTime` fields. After applying its existing surrounding-whitespace stripping, the model SHALL accept `path` only in canonical `/<segments>/` format: the path SHALL start and end with `/`, have length greater than `2`, and contain no repeated slash, query delimiter (`?`), fragment delimiter (`#`), or whitespace. Each segment between slashes SHALL be non-empty and SHALL NOT equal `.` or `..`. Invalid paths SHALL cause model construction to raise Pydantic `ValidationError`; the model SHALL NOT normalize or rewrite the path.

#### Scenario: Valid canonical path and rank
- **GIVEN** a canonical path such as `/AI/post/` and a rank greater than or equal to `1`
- **WHEN** `PopularArticle` is instantiated
- **THEN** it produces a model containing only `path` and `rank` with the supplied canonical path

#### Scenario: Existing surrounding whitespace is stripped before validation
- **GIVEN** a path value with whitespace only before or after the canonical path `/AI/post/`
- **WHEN** `PopularArticle` is instantiated
- **THEN** the surrounding whitespace is stripped and the model stores `/AI/post/`

#### Scenario: Reject non-canonical path forms
- **GIVEN** a path that is missing a leading slash or trailing slash, has repeated slashes, contains query or fragment delimiters, contains whitespace within the path, contains a `.` or `..` segment, or is only `/`
- **WHEN** `PopularArticle` is instantiated
- **THEN** model construction raises Pydantic `ValidationError` without normalizing the path

#### Scenario: Reject empty path or invalid rank
- **GIVEN** an empty path or a rank less than `1`
- **WHEN** `PopularArticle` is instantiated
- **THEN** model construction raises Pydantic `ValidationError`

<!-- @trace
source: validate-popular-article-canonical-path
updated: 2026-12-16
code:
  - src/github_profile/models/popular_article.py
tests:
  - tests/test_popular_article_model.py
-->
