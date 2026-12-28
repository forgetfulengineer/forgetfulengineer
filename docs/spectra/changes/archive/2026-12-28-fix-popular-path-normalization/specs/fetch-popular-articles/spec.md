## MODIFIED Requirements

### Requirement: Normalize and deduplicate article paths
The fetcher SHALL normalize each `data.month` item's `path` into a canonical `/<segments>/` format while preserving original character casing and path hierarchy. Normalization SHALL strip surrounding whitespace from the whole input, strip `?query` and `#fragment` components without stripping semicolon parameters (`;`) from path segments, decode percent-encoded characters via `unquote`, collapse repeated internal slashes, re-encode literal `%`, `?` and `#` characters within path segments as `%25`, `%3F` and `%23`, respectively, and ensure a single leading `/` and trailing `/`. The fetcher SHALL reject non-string values, empty or root-only paths (`"/"`), full URLs and protocol-relative URLs (any input that has a URL scheme, any non-empty netloc, or a `//` prefix either before or after percent-decoding and whitespace stripping), path traversal segments (`"."` or `".."`), and decoded path segments containing any whitespace character. It SHALL log a warning and skip rejected entries. Whitespace in the query or fragment SHALL NOT cause rejection because those components are removed before path-segment validation. Duplicate entries that resolve to the same normalized `path` SHALL be deduplicated by keeping only the first occurrence.

#### Scenario: Normalize path format variations while preserving case
- **GIVEN** `data.month` entries with varying leading/trailing slashes, repeated internal slashes, percent-encoding, semicolon parameters, or trailing `?query` / `#fragment`
- **WHEN** the fetcher normalizes each `path`
- **THEN** equivalent valid paths resolve to the same `/<segments>/` string with original casing, semicolon parameters, and `%3F` / `%23` segment delimiters preserved and are deduplicated, while full URLs, protocol-relative `//` prefixes, and percent-encoded URL bypasses are rejected and skipped

##### Example: Path normalization and invalid path rejection
| Raw Input `path` | Expected Normalized `path` | Notes |
| --- | --- | --- |
| `"AI/antigravity-ide-conversation-recovery"` | `"/AI/antigravity-ide-conversation-recovery/"` | Missing leading and trailing slashes |
| `"/Other//Tool/Unix-imestamp-Conversion/"` | `"/Other/Tool/Unix-imestamp-Conversion/"` | Repeated internal slashes collapsed, case preserved |
| `"/AI/post/?utm_source=github#top"` | `"/AI/post/"` | Query and fragment stripped |
| `"/AI/%70ost/"` | `"/AI/post/"` | Percent-encoding decoded |
| `"/AI/post;v=1"` | `"/AI/post;v=1/"` | Trailing semicolon parameter preserved |
| `"/AI/post%3Bv=1?q=1#top"` | `"/AI/post;v=1/"` | Encoded semicolon decoded while query and fragment stripped |
| `"/AI/post%3Fx=1/"` | `"/AI/post%3Fx=1/"` | Encoded `?` preserved as `%3F` |
| `"/AI/post%23top/"` | `"/AI/post%23top/"` | Encoded `#` preserved as `%23` |
| `""` or `"/"` | skipped (invalid) | Empty or root-only path |
| `"https://forgetfulengineer.github.io/AI/post/"` | skipped (invalid) | Full URL rejected |
| `"//Other//Tool/Unix-imestamp-Conversion/"` | skipped (invalid) | Leading `//` prefix rejected |
| `"//localhost/AI/post/"` | skipped (invalid) | Dotless netloc protocol-relative URL rejected |
| `"//cdn.example.com/AI/post/"` | skipped (invalid) | Protocol-relative URL with netloc rejected |
| `"%2F%2Fevil.com/AI/post/"` | skipped (invalid) | Percent-encoded `//` prefix rejected |
| `"https%3A//evil.com/AI/post/"` | skipped (invalid) | Percent-encoded scheme rejected |
| `"https%3A%2F%2Fevil.com%2FAI%2Fpost%2F"` | skipped (invalid) | Fully percent-encoded URL rejected |
| `"/AI/../secret/"` | skipped (invalid) | Path traversal rejected |
| `"/AI/post%09/"` | skipped (invalid) | Decoded segment contains a tab |
| `"/AI/post%20/"` | skipped (invalid) | Decoded segment ends with a space |

#### Scenario: Trim surrounding input whitespace and ignore query or fragment whitespace
- **GIVEN** a path with surrounding input whitespace, or a valid path followed by query or fragment text containing whitespace
- **WHEN** the fetcher normalizes the path
- **THEN** it trims only the whole input's surrounding whitespace and removes query or fragment text before validating path segments, returning the canonical path for each valid path

##### Example: Whitespace outside path segments
| Raw Input `path` | Expected Normalized `path` | Notes |
| --- | --- | --- |
| `"  /AI/post/  "` | `"/AI/post/"` | Whole-input surrounding whitespace is stripped |
| `"/AI/post/?q=two words#section one"` | `"/AI/post/"` | Query and fragment whitespace is outside the path segments |

#### Scenario: Skip paths with whitespace in decoded segments and retain contiguous ranking
- **GIVEN** `data.month` contains a path with a percent-encoded whitespace character between valid entries
- **WHEN** `fetch_popular_articles` processes the list
- **THEN** it logs a warning and skips the invalid path, returns the other valid unique articles in API order, and assigns contiguous ranks starting at `1`

#### Scenario: Repeated normalization preserves encoded percent signs
- **GIVEN** a path `/Topic/100%2520done/`
- **WHEN** the path is normalized twice
- **THEN** both results are `/Topic/100%2520done/`
- **AND** every valid normalized path is unchanged by subsequent normalization

#### Scenario: Preserve reserved characters and Unicode across normalization
- **GIVEN** paths containing `%25`, `%3F`, `%23` or percent-encoded Unicode
- **WHEN** each path is normalized twice
- **THEN** both results are identical, retaining encoded reserved characters and decoded Unicode

#### Scenario: Reject a decoded space
- **GIVEN** a path `/Topic/100%20done/`
- **WHEN** the path is normalized
- **THEN** normalization returns None

### Requirement: Canonicalize Atom Feed paths and select newest duplicate
The Atom fetcher (`fetch_articles_by_paths`) and the popular article coordinator (`fetch_popular_article_results`) SHALL canonicalize Atom entry URL paths, requested query paths, and coordinator lookup keys using the same canonical `/<segments>/` normalization rules as `normalize_popular_path` before indexing and matching. Canonicalization SHALL preserve original character casing, path hierarchy, and `%3F` / `%23` reserved character encoding, and SHALL NOT alter `Article.url` or the Popular API ranking order. When multiple Atom Feed entries resolve to the same canonical path, the system SHALL select the entry with the latest full `published_at` timestamp (returning its `title`, `published` date, `categories`, and `tags`). When duplicate entries have identical `published_at` timestamps, the system SHALL preserve the first-appearing entry in Feed order. Distinct canonical paths SHALL NOT be merged.

#### Scenario: Match percent-encoded Unicode Atom URL against decoded Unicode Popular Path
- **GIVEN** a `PopularArticle` with decoded Unicode `path` `"/2025/01/01/中文文章/"` and rank `1`
- **AND** an Atom Feed entry whose `<link>` URL has percent-encoded Unicode path `"/2025/01/01/%E4%B8%AD%E6%96%87%E6%96%87%E7%AB%A0/"`
- **WHEN** `fetch_popular_article_results` resolves the monthly popular list
- **THEN** the coordinator matches the Atom entry and returns `metadata_source == "atom"` at rank `1`
- **AND** no Algolia query is sent for that path

#### Scenario: Preserve casing and reserved character encoding during canonical matching
- **GIVEN** Atom Feed entries and requested paths containing mixed casing, multi-segment hierarchy, or `%3F` / `%23` reserved characters
- **WHEN** `fetch_articles_by_paths` and `fetch_popular_article_results` canonicalize paths for indexing and lookup
- **THEN** paths match if and only if their `normalize_popular_path` canonical forms are equal
- **AND** entries with different casing or distinct canonical paths are not merged

##### Example: Canonical matching and non-merging cases
| Atom Entry URL Path | Requested Popular Path | Match Expected | Notes |
| --- | --- | --- | --- |
| `/AI/%E4%B8%AD%E6%96%87/` | `/AI/中文/` | Yes | Percent-encoded Unicode matches decoded Unicode |
| `/AI/Why%3FTest%231/` | `/AI/Why%3FTest%231/` | Yes | Reserved `?` and `#` remain `%3F` and `%23` |
| `/AI/Post-One/` | `/ai/post-one/` | No | Original casing is preserved; distinct canonical paths |

#### Scenario: Select newest metadata when Atom Feed contains duplicate canonical paths
- **GIVEN** an Atom Feed containing two entries resolving to the same canonical path, where an older entry appears before a newer entry with distinct `title`, `published`, `categories`, and `tags`
- **WHEN** `fetch_articles_by_paths` builds the article list
- **THEN** it returns the metadata (`title`, `published`, `categories`, `tags`) of the entry with the latest `published_at` timestamp

#### Scenario: Preserve first-appearing entry when duplicate entries share identical published_at
- **GIVEN** an Atom Feed containing two entries resolving to the same canonical path with identical `published_at` timestamps
- **WHEN** `fetch_articles_by_paths` builds the article list
- **THEN** it retains the entry that appeared first in Feed order

#### Scenario: Use canonical keys without changing result identity
- **GIVEN** a PopularArticle with path `/AI/%70ost/` and rank 1
- **AND** the Atom Feed contains an article at `/AI/post/`
- **WHEN** the coordinator resolves the article
- **THEN** the result has metadata_source `atom` without an Algolia query for that article
- **AND** the result retains path `/AI/%70ost/` and rank 1

#### Scenario: Resolve equivalent inputs independently
- **GIVEN** multiple input articles with distinct paths that normalize to the same key
- **WHEN** the coordinator resolves the list
- **THEN** each result retains its original path and rank in input order

#### Scenario: Match double-encoded paths in Atom
- **GIVEN** a Popular Path and an Atom entry URL with path `/Topic/100%2520done/`
- **WHEN** the coordinator resolves the article
- **THEN** the result uses the Atom metadata without querying Algolia for that article

#### Scenario: Resolve an Atom miss with a canonical Algolia key
- **GIVEN** a valid input path `/AI/%70ost/` with no matching Atom entry
- **AND** Algolia returns a unique exact hit for the canonical path and slug
- **WHEN** the coordinator resolves the article
- **THEN** the result uses Algolia metadata and retains the original input path and rank

#### Scenario: Skip lookup for an invalid path
- **GIVEN** an input path that cannot be normalized
- **WHEN** the coordinator resolves the list
- **THEN** it does not query Algolia for that path and returns a fallback result for that input

