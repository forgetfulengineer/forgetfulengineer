## MODIFIED Requirements

### Requirement: Classify categories and tags by Atom category scheme
The fetcher SHALL classify each `<category>` element using its `scheme` URL path rather than guessing from `term` text: `scheme` paths containing `/categories/` map to `categories`, `scheme` paths containing `/tags/` map to `tags`, and any `<category>` with a missing, unrecognized, or syntactically invalid `scheme` URI (such as one raising `ValueError` during URL parsing) SHALL be ignored without aborting parsing of the entry or feed. Both `categories` and `tags` SHALL be deduplicated while preserving first-seen order.

#### Scenario: Extract categories and tags from Atom schemes
- **GIVEN** an Atom entry with `<category>` elements carrying `/categories/` and `/tags/` schemes
- **WHEN** the fetcher extracts metadata
- **THEN** terms are placed into `categories` and `tags` respectively without cross-contamination

##### Example: Scheme-based classification
- **GIVEN** an entry with categories `(term="Backend", scheme="https://forgetfulengineer.github.io/categories/Backend/")`, `(term="PHP", scheme="https://forgetfulengineer.github.io/categories/Backend/PHP/")`, and `(term="php", scheme="https://forgetfulengineer.github.io/tags/php/")`
- **WHEN** the entry is parsed
- **THEN** `categories` is `["Backend", "PHP"]` and `tags` is `["php"]`

#### Scenario: Ignore category with missing or unexpected scheme
- **GIVEN** an Atom entry containing `<category term="Featured" scheme="https://example.com/topics/featured/"/>` and `<category term="Uncategorized"/>` (no `scheme`)
- **WHEN** the entry is parsed
- **THEN** both elements are ignored and appear in neither `categories` nor `tags`

#### Scenario: Ignore category with malformed scheme URI
- **GIVEN** an Atom entry containing a `<category term="Broken" scheme="http://[::1"/>` alongside `<category term="AI" scheme="https://forgetfulengineer.github.io/categories/AI/"/>`
- **WHEN** the entry is parsed
- **THEN** the malformed category is ignored without raising an error, and `categories` is `["AI"]`

#### Scenario: Deduplicate repeated terms within categories or tags
- **GIVEN** an Atom entry containing duplicate `<category>` terms under `/tags/`
- **WHEN** the entry is parsed
- **THEN** `tags` contains each unique term once in first-seen order

### Requirement: Sort, deduplicate, and limit latest articles
The fetcher SHALL preserve sub-second precision when parsing ISO-8601 `published` timestamps (falling back to `feedparser`'s `published_parsed` when `published` is absent or not ISO-8601), deduplicate valid entries by normalized `url`, sort them internally by full parsed UTC `published` `datetime` in descending order (newest first, preserving intra-day and sub-second ordering) before converting `published` to `date`, and return at most 5 `Article` instances without performing JSON storage, README rendering, or Git operations.

#### Scenario: Return at most 5 articles sorted by published descending
- **GIVEN** a valid Atom feed containing 7 distinct entries with varying `published` and `updated` timestamps
- **WHEN** the fetcher processes the feed
- **THEN** it returns exactly 5 `Article` instances ordered from newest `published` to oldest `published`, ignoring `updated` for ordering

##### Example: Latest 5 selection
- **GIVEN** 7 entries published on `Nov 01`, `Nov 05`, `Nov 03`, `Nov 10`, `Nov 08`, `Nov 12`, and `Nov 02` (even if `Nov 01` has `updated` of `Nov 20`)
- **WHEN** the fetcher returns the latest articles
- **THEN** the returned list contains `[Nov 12, Nov 10, Nov 08, Nov 05, Nov 03]`

#### Scenario: Preserve sub-second precision for intra-second sorting and deduplication
- **GIVEN** a valid Atom feed containing two distinct entries published within the same second (`2026-11-23T11:04:22.100Z` appearing before `2026-11-23T11:04:22.900Z`) and two entries sharing the same normalized `url` within the same second (`2026-11-23T11:04:22.200Z` titled `"Older"` and `2026-11-23T11:04:22.800Z` titled `"Newer"`)
- **WHEN** the fetcher processes the feed
- **THEN** the distinct entries are ordered with `.900Z` before `.100Z`, and the deduplicated `url` retains `"Newer"`

#### Scenario: Fallback to published_parsed for non-ISO-8601 timestamps
- **GIVEN** a valid feed entry whose `published` timestamp uses a non-ISO-8601 format (such as RFC 2822 `Mon, 23 Nov 2026 11:04:22 GMT`) that `feedparser` parses into `published_parsed`
- **WHEN** the fetcher processes the entry
- **THEN** the fetcher falls back to `published_parsed` and includes the entry in the returned `Article` list

#### Scenario: Deduplicate entries sharing the same URL
- **GIVEN** a feed containing two entries with the same normalized `url`
- **WHEN** the fetcher deduplicates the entries
- **THEN** only the newest `Article` for that URL appears in the output

#### Scenario: Fewer than 5 valid entries in feed
- **GIVEN** a valid Atom feed containing only 2 valid entries
- **WHEN** the fetcher processes the feed
- **THEN** it returns those 2 `Article` instances sorted by `published` descending
