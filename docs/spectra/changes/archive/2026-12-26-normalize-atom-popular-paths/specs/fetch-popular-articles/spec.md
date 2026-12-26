## ADDED Requirements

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
