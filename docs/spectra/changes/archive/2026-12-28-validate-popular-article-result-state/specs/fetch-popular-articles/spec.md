## MODIFIED Requirements

### Requirement: Enrich monthly popular articles from Atom before Algolia
The system SHALL preserve the Popular API monthly order and rank while resolving each article's metadata from the complete Atom Feed first. When fetching the Atom Feed for popular path resolution, `fetch_articles_by_paths` SHALL reject any incomplete or unparseable Feed—whenever `feedparser` flags `bozo` with an exception other than `NonXMLContentType`, or lacks `version`, even when `parsed.entries` is non-empty—by raising `FeedParseError` instead of treating partially parsed entries as a complete Feed for Atom miss detection. When `bozo_exception` is `feedparser.NonXMLContentType` and `version` is present, parsing SHALL continue. In `FeedParseError` messages, `fetch_articles_by_paths` SHALL include only the safe scheme, host (with brackets for IPv6), port, and path, omitting userinfo, query, and fragment; if the URL cannot be safely parsed for display, it SHALL use `<redacted URL>` and SHALL NOT expose the raw URL. The system SHALL only query Algolia for Popular Paths absent from the complete Atom Feed. The system SHALL return a result for every PopularArticle with path, rank, article (a validated Article or null), and metadata_source ("atom", "algolia", or "fallback"). Atom and Algolia results SHALL use the existing Article contract, including published as a UTC date. Unresolved results SHALL retain path and rank, set article to null, and use metadata_source "fallback". The `PopularArticleResult` model SHALL enforce cross-field consistency between `article` and `metadata_source` during validation (including construction through `from_popular_article`): `metadata_source` `"fallback"` SHALL require `article` to be null, and `metadata_source` `"atom"` or `"algolia"` SHALL require a non-null validated `Article`; contradictory combinations SHALL raise Pydantic `ValidationError`. Popular API pageviews SHALL NOT be included in the result model.

#### Scenario: Reuse metadata from anywhere in the complete Atom Feed
- **GIVEN** a monthly PopularArticle Path appears in the Atom Feed outside the latest five returned by fetch_latest_articles
- **WHEN** the popular metadata integration resolves the monthly list
- **THEN** it returns the Feed metadata as an Article with metadata_source "atom"
- **AND** it does not send an Algolia query for that Path

#### Scenario: Query Algolia only for Popular Paths missing from Atom
- **GIVEN** the monthly PopularArticle list contains one Path present in the full Atom Feed and one Path absent from it
- **WHEN** the popular metadata integration resolves the monthly list
- **THEN** the result order and ranks match the PopularArticle input
- **AND** only the absent Path is sent to Algolia

#### Scenario: Reject partially parsed Atom Feed instead of treating missing paths as Atom misses
- **GIVEN** an HTTP client returning `200 OK` with malformed Atom XML where `feedparser` flags `bozo` with an exception other than `NonXMLContentType` (or lacks `version`) and still returns one or more `<entry>` elements
- **WHEN** `fetch_articles_by_paths` runs for one or more Popular Paths
- **THEN** it raises `FeedParseError` instead of returning partial entries
- **AND** the coordinator does not treat absent Popular Paths as Atom misses or query Algolia for them

#### Scenario: Allow NonXMLContentType Atom Feed with valid version during popular path resolution
- **GIVEN** an HTTP client returning `200 OK` with a non-XML `Content-Type` header (such as `text/plain`) and a well-formed Atom XML body for which `feedparser` sets `bozo_exception` to `NonXMLContentType` and sets `version`
- **WHEN** `fetch_articles_by_paths` runs for a Popular Path present in the Feed
- **THEN** it does not raise `FeedParseError` and returns the matching `Article`

#### Scenario: Redact feed URL secrets and malformed URLs on parse failure during popular path resolution
- **GIVEN** an HTTP client returning a malformed Atom payload for `https://user:secret@example.com:8443/atom.xml?token=abc#frag` or a malformed feed URL such as `https://user:secret@example.com:bad/atom.xml?token=abc`
- **WHEN** `fetch_articles_by_paths` raises `FeedParseError`
- **THEN** for the valid URL, the exception message contains `https://example.com:8443/atom.xml` and excludes `user`, `secret`, `token=abc`, and `frag`
- **AND** for the malformed URL, the exception message contains `<redacted URL>` and excludes the raw URL

#### Scenario: Preserve an unresolved Popular Path
- **GIVEN** a monthly PopularArticle Path absent from Atom and Algolia returns no exactly matching hit
- **WHEN** the popular metadata integration resolves the monthly list
- **THEN** the result retains the Path and rank, has article set to null, and has metadata_source "fallback"

#### Scenario: Reject contradictory article and metadata_source combinations
- **GIVEN** a valid `path`, a valid `rank`, and either a validated `Article` or `None`
- **WHEN** `PopularArticleResult` is instantiated directly or via `from_popular_article` with a contradictory `article` and `metadata_source` pair
- **THEN** model validation raises Pydantic `ValidationError`

##### Example: Cross-field state consistency cases
| `metadata_source` | `article` | Expected | Notes |
| --- | --- | --- | --- |
| `"atom"` | validated `Article` | Accepted | Resolved from Atom Feed |
| `"algolia"` | validated `Article` | Accepted | Resolved from Algolia |
| `"fallback"` | `None` | Accepted | Unresolved popular path |
| `"atom"` | `None` | Raises `ValidationError` | Resolved source requires an `Article` |
| `"algolia"` | `None` | Raises `ValidationError` | Resolved source requires an `Article` |
| `"fallback"` | validated `Article` | Raises `ValidationError` | Fallback source requires `article=None` |
