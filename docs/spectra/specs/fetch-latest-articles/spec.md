# fetch-latest-articles Specification

## Purpose

Fetches the configured Atom feed once via `fetch_atom_entries()`, parses valid entries into frozen `ParsedAtomEntry` snapshots, and deduplicates them into a complete canonical-path `dict[str, ParsedAtomEntry]` without sorting, limiting entry count, or checking cover images. Cover image resolution is handled independently by `resolve_cover_url()`, and sorting or limiting to the latest N articles is downstream responsibility.

## Requirements

### Requirement: Fetch Atom feed over HTTP
The `fetch_atom_entries` fetcher SHALL retrieve the Atom feed from the configured URL (defaulting to `https://forgetfulengineer.github.io/atom.xml`) using `httpx` and following HTTP redirects (`follow_redirects=True`), accepting an optional injected `httpx.Client` for reuse and testability. The fetcher SHALL pass raw response bytes (`response.content`) together with normalized `response_headers` carrying an absolute `content-location` base URI to `feedparser.parse` so non-XML payloads are never interpreted as file paths or URLs, XML encoding declarations are honored, and relative entry `<link>` values resolve against the base URI. When the HTTP response includes a non-whitespace `Content-Location` header, `response_headers` SHALL resolve that header value to an absolute URI against the final response URL and use it as `content-location`; when `Content-Location` is absent or whitespace-only, `response_headers` SHALL fall back to the final response URL as `content-location` (while XML `xml:base` remains honored by `feedparser` per RFC 3986). When the HTTP response omits `Content-Type` (or provides an empty/whitespace-only value), `response_headers` SHALL default `content-type` to `application/xml` without a `charset` parameter so payloads lacking an XML encoding declaration decode as UTF-8 rather than `iso-8859-1` while XML encoding declarations remain respected. The fetcher SHALL raise `FeedParseError` on unparseable or incomplete feed payloads—whenever `feedparser` flags `bozo` with an exception other than `NonXMLContentType`, or lacks `version`, even when `parsed.entries` is non-empty—so downstream callers never mistake a failed or truncated fetch for a complete or empty feed. When `bozo_exception` is `feedparser.NonXMLContentType` and `version` is present, parsing SHALL continue. In `FeedParseError` messages, the fetcher SHALL include only the configured feed URL's safe scheme, host (with brackets for IPv6), port, and path, omitting userinfo, query, and fragment; if the URL cannot be safely parsed for display, the fetcher SHALL use the fixed placeholder `<redacted URL>` and SHALL NOT expose the raw URL. The fetcher SHALL raise an explicit error on HTTP errors, timeouts, or connection failures.

#### Scenario: Successful HTTP 200 fetch and parse
- **GIVEN** an HTTP client returning `200 OK` with a valid Atom XML payload
- **WHEN** `fetch_atom_entries` runs
- **THEN** the response body is parsed via `feedparser` and returned as a canonical-path dict of `ParsedAtomEntry` instances

#### Scenario: Follow an HTTP redirect to the Atom feed
- **GIVEN** an HTTP client returning a `301` or `302` redirect from the configured feed URL to a valid Atom feed response
- **WHEN** `fetch_atom_entries` runs
- **THEN** it requests the redirect target and parses the final response body into `ParsedAtomEntry` instances

#### Scenario: Non-UTF-8 XML decoded via XML declaration
- **GIVEN** an HTTP client returning `200 OK` with raw XML bytes declaring a non-UTF-8 encoding (such as `iso-8859-1`) and no charset in the HTTP `Content-Type` header
- **WHEN** `fetch_atom_entries` runs
- **THEN** `feedparser` decodes the bytes using the XML encoding declaration and returns `ParsedAtomEntry` instances without mojibake

#### Scenario: UTF-8 feed without Content-Type header or XML declaration
- **GIVEN** an HTTP client returning `200 OK` with no `Content-Type` header and raw UTF-8 Atom XML bytes containing non-ASCII characters (such as Traditional Chinese) without an `<?xml ...?>` declaration
- **WHEN** `fetch_atom_entries` runs
- **THEN** `response_headers` defaults `content-type` to `application/xml` without a `charset` parameter, `feedparser` decodes the payload as UTF-8, and the returned `ParsedAtomEntry` fields preserve the original UTF-8 text without mojibake

#### Scenario: Relative entry link resolved against final response URL
- **GIVEN** an HTTP client returning `200 OK` for `https://forgetfulengineer.github.io/atom.xml` with no `Content-Location` header (or only a whitespace-only `Content-Location` value) and an Atom entry containing a relative `<link href="/posts/hello/"/>` and no `xml:base`
- **WHEN** `fetch_atom_entries` runs
- **THEN** the resolved entry `url` is `https://forgetfulengineer.github.io/posts/hello/`

#### Scenario: Relative entry link resolved against Content-Location header
- **GIVEN** an HTTP client returning `200 OK` with a non-whitespace `Content-Location` header and an Atom entry containing a relative `<link>` and no `xml:base`
- **WHEN** `fetch_atom_entries` runs
- **THEN** `Content-Location` is resolved to an absolute URI against the final response URL and used as the base URI for `<link>`, taking precedence over the final response URL

##### Example: Relative and absolute Content-Location base resolution
| Final Response URL | Content-Location Header | Entry `<link>` | Expected Entry `url` |
| --- | --- | --- | --- |
| `https://forgetfulengineer.github.io/feeds/atom.xml` | `/blog/atom.xml` | `posts/hello/` | `https://forgetfulengineer.github.io/blog/posts/hello/` |
| `https://forgetfulengineer.github.io/feeds/atom.xml` | `https://cdn.example.com/blog/atom.xml` | `posts/hello/` | `https://cdn.example.com/blog/posts/hello/` |

#### Scenario: HTTP error response
- **GIVEN** an HTTP client returning a non-2xx status code (such as `404` or `500`)
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher raises an HTTP status error without returning partial or empty data

#### Scenario: Request timeout or connection failure
- **GIVEN** an HTTP client raising a timeout or network transport exception
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher propagates or wraps the transport error explicitly

#### Scenario: Malformed or non-feed XML payload
- **GIVEN** an HTTP client returning `200 OK` with invalid XML, non-`<`-prefixed plain text, or non-Atom/non-RSS content where `feedparser` flags a fatal `bozo` error or lacks `version` and yields no valid feed entries
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher raises `FeedParseError` without attempting external URL or local file reads

#### Scenario: Bozo or versionless feed with partial entries is rejected
- **GIVEN** an HTTP client returning `200 OK` with malformed XML where `feedparser` flags `bozo` with an exception other than `NonXMLContentType` (or lacks `version`) and still returns one or more `<entry>` elements (whether valid or invalid)
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher raises `FeedParseError` instead of returning partial entries or an empty dict

#### Scenario: NonXMLContentType feed with valid version continues parsing
- **GIVEN** an HTTP client returning `200 OK` with a non-XML `Content-Type` header (such as `text/plain`) and a well-formed Atom XML body for which `feedparser` sets `bozo_exception` to `NonXMLContentType` and sets `version`
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher does not raise `FeedParseError` and returns `ParsedAtomEntry` instances

#### Scenario: Feed parse error redacts URL secrets and malformed URLs
- **GIVEN** an HTTP client returning a malformed Atom payload for `https://user:secret@example.com:8443/atom.xml?token=abc#frag` or a malformed feed URL such as `https://user:secret@example.com:bad/atom.xml?token=abc`
- **WHEN** `fetch_atom_entries` raises `FeedParseError`
- **THEN** for the valid URL, the exception message contains `https://example.com:8443/atom.xml` and excludes `user`, `secret`, `token=abc`, and `frag`
- **AND** for the malformed URL, the exception message contains `<redacted URL>` and excludes the raw URL

#### Scenario: Valid empty Atom feed returns empty dict
- **GIVEN** an HTTP client returning `200 OK` with a well-formed Atom `<feed>` document (`bozo` is false and `version` is present) containing zero `<entry>` elements
- **WHEN** `fetch_atom_entries` runs
- **THEN** the fetcher returns `{}`


<!-- @trace
source: refactor-fetcher-layer
updated: 2026-12-31
code:
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/atom.py
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/popular_article_result.py
tests:
  - tests/test_atom_fetcher.py
  - tests/test_popular_article_result_model.py
  - tests/test_popular_articles.py
-->

---
### Requirement: Normalize and validate Article data model
The `Article` Pydantic model SHALL define required fields `title` (non-empty `str`), `url` (`HttpUrl`), `cover` (`HttpUrl`), and `published` (UTC `date`), and optional fields `categories` (`list[str]`, default `[]`) and `tags` (`list[str]`, default `[]`). The model SHALL NOT include `updated`, `summary`, or `author` fields. Timezone-aware `published` timestamps SHALL be converted to UTC before extracting the calendar date. Entries missing required fields or with unparseable `published` timestamps SHALL be excluded rather than filled with `updated` or the current time.

#### Scenario: Normalize timezone-aware published timestamps to UTC date
- **GIVEN** Atom entries or model inputs containing `published` timestamps in different timezones
- **WHEN** `Article` normalizes `published`
- **THEN** `published` is converted to UTC and stored as a `date`

##### Example: Timezone normalization to UTC date
| Input `published` | Normalized `published` (`date`) |
| --- | --- |
| `2026-11-23T11:04:22.000Z` | `2026-11-23` |
| `2026-11-23T19:04:22+08:00` | `2026-11-23` |
| `2026-11-23T01:00:00+08:00` | `2026-11-22` |

#### Scenario: Missing or unparseable published timestamp
- **GIVEN** an Atom entry with `updated` present but `published` missing or unparseable
- **WHEN** the fetcher processes the feed entries
- **THEN** the entry is excluded from the returned map and `updated` or current time is NOT substituted

#### Scenario: Missing or invalid required fields
- **GIVEN** an Atom entry missing `title` or `link.href`, or containing an invalid URL or cover URL
- **WHEN** the fetcher or model validates `Article`
- **THEN** invalid entries are excluded without crashing valid entries in the same feed, and direct invalid `Article` instantiation raises `ValidationError`

#### Scenario: Missing optional categories and tags
- **GIVEN** an Atom entry with valid `title`, `link.href`, `cover`, and `published`, and no `category` elements
- **WHEN** the fetcher builds the `ParsedAtomEntry`
- **THEN** `categories` and `tags` both default to `[]`


<!-- @trace
source: fetch-latest-articles
updated: 2026-12-03
code:
  - pyproject.toml
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/atom.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/article.py
  - tests/fixtures/atom_sample.xml
  - uv.lock
tests:
  - tests/test_article_model.py
  - tests/test_atom_fetcher.py
-->

---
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


<!-- @trace
source: fix-atom-precision-and-scheme-fallback
updated: 2026-12-07
code:
  - src/github_profile/fetchers/atom.py
tests:
  - tests/test_atom_fetcher.py
-->

---
### Requirement: Resolve and verify article cover image
The public `resolve_cover_url(article_url, *, client, max_attempts=3)` function SHALL derive the candidate cover URL as `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` where `<slug>` is the final non-empty path segment of `article_url`, verify loadability via the supplied `httpx.Client` (`HEAD` with redirects followed, falling back to streaming `GET` on `405`), treat only HTTP `2xx` (`200 <= status_code < 300`) responses as valid cover availability, retry transient failures and unfollowed `3xx` responses (timeouts, transport errors, `5xx`, `429`, `3xx`) up to `max_attempts` total attempts, and fall back to `https://forgetfulengineer.github.io/img/og_image.png` immediately on `404`/`410` (or other non-`429` `4xx`) or empty slug or after `max_attempts` failed attempts.

#### Scenario: Cover image loads successfully via HEAD
- **GIVEN** an article URL `https://forgetfulengineer.github.io/Backend/Linux/Understanding-Data-Redirection/` and a `200 OK` `HEAD` response for `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`
- **WHEN** `resolve_cover_url` is called
- **THEN** it returns `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`

#### Scenario: Cover image HEAD returns 405 and GET succeeds
- **GIVEN** a `405 Method Not Allowed` `HEAD` response followed by a `200 OK` streaming `GET` response for the candidate cover URL
- **WHEN** `resolve_cover_url` is called
- **THEN** it returns the candidate `.webp` URL

#### Scenario: Cover image returns 404 without unnecessary retries
- **GIVEN** a `404 Not Found` response for the candidate cover URL
- **WHEN** `resolve_cover_url` is called
- **THEN** it falls back immediately to `https://forgetfulengineer.github.io/img/og_image.png` on the first attempt without retrying 3 times

#### Scenario: Cover image retries transient errors up to 3 times
- **GIVEN** transient failures (such as timeout or `503`) on the first 2 attempts
- **WHEN** the 3rd attempt returns `200 OK`
- **THEN** `resolve_cover_url` returns the candidate `.webp` URL

#### Scenario: Cover image falls back after 3 failed attempts
- **GIVEN** transient failures on all 3 attempts for the candidate cover URL
- **WHEN** `resolve_cover_url` is called
- **THEN** it returns `https://forgetfulengineer.github.io/img/og_image.png` without raising an exception

#### Scenario: Unfollowed 3xx cover response retries and falls back
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on all 3 attempts
- **WHEN** `resolve_cover_url` is called
- **THEN** it does NOT accept the `3xx` response as valid, retries up to 3 total attempts, and returns `https://forgetfulengineer.github.io/img/og_image.png`

#### Scenario: Unfollowed 3xx cover response recovers on retry
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on the first attempt and `200 OK` on the retry attempt
- **WHEN** `resolve_cover_url` is called
- **THEN** it retries and returns the candidate `.webp` URL


<!-- @trace
source: refactor-fetcher-layer
updated: 2026-12-31
code:
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/atom.py
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/popular_article_result.py
tests:
  - tests/test_atom_fetcher.py
  - tests/test_popular_article_result_model.py
  - tests/test_popular_articles.py
-->

---
### Requirement: Reject non-finite latest Atom fetch timeout before requests
`fetch_atom_entries` SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. It SHALL raise `ValueError` for `NaN`, positive infinity, negative infinity, zero, and negative values.

#### Scenario: Reject invalid Atom fetch timeout before request
- **GIVEN** `fetch_atom_entries` receives `NaN`, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the fetcher is called with an HTTP client
- **THEN** it raises `ValueError` before sending an HTTP request


<!-- @trace
source: refactor-fetcher-layer
updated: 2026-12-31
code:
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/atom.py
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/popular_article_result.py
tests:
  - tests/test_atom_fetcher.py
  - tests/test_popular_article_result_model.py
  - tests/test_popular_articles.py
-->

---
### Requirement: Deduplicate Atom entries into canonical path map
`fetch_atom_entries` SHALL retrieve the Atom feed once without performing cover image HTTP checks, parse each valid entry into a frozen `ParsedAtomEntry` (preserving `title`, `url`, full UTC naive `published_at: datetime`, `categories`, and `tags`), and return a `dict[str, ParsedAtomEntry]` keyed by the canonical `/<segments>/` path returned by `normalize_popular_path(urlsplit(str(entry.url)).path)`. Entries whose URL path cannot be normalized SHALL be logged with a warning and skipped without failing valid entries. When multiple valid entries resolve to the same canonical path, the fetcher SHALL retain the entry with the latest `published_at` timestamp; when duplicate entries share identical `published_at` timestamps, it SHALL preserve the first-appearing entry in feed order.

#### Scenario: Return canonical path map without checking cover images
- **GIVEN** an HTTP client returning `200 OK` with a valid Atom feed containing multiple distinct articles
- **WHEN** `fetch_atom_entries` runs
- **THEN** it performs exactly one HTTP `GET` request for the feed and issues zero `HEAD` or cover `GET` requests
- **AND** it returns a `dict` keyed by each entry's canonical `/<segments>/` path with `ParsedAtomEntry` values carrying full `published_at` precision

#### Scenario: Select newest metadata for duplicate canonical paths
- **GIVEN** a valid Atom feed containing two entries whose URL paths normalize to the same canonical path (such as percent-encoded Unicode matching decoded Unicode), where the earlier entry has an older `published_at` than the later entry
- **WHEN** `fetch_atom_entries` runs
- **THEN** the returned map contains one entry for that canonical path holding the `title`, `published_at`, `categories`, and `tags` from the newer entry

##### Example: Canonical deduplication and precision cases
| Entry 1 URL / `published_at` | Entry 2 URL / `published_at` | Retained Entry |
| --- | --- | --- |
| `/AI/%E4%B8%AD%E6%96%87/` at `2026-11-23T11:04:22.200Z` | `/AI/中文/` at `2026-11-23T11:04:22.800Z` | Entry 2 (`.800Z`) |
| `/AI/Post-One/` at `2026-11-25T12:30:00Z` | `/AI/Post-One/` at `2026-11-25T12:30:00Z` | Entry 1 (first-seen) |
| `/AI/Post-One/` at `2026-11-25T12:30:00Z` | `/ai/post-one/` at `2026-11-26T12:30:00Z` | Both retained (case preserved) |

#### Scenario: Preserve sub-second precision and fallback to published_parsed
- **GIVEN** a valid Atom feed containing an ISO-8601 entry with fractional seconds (`2026-11-23T11:04:22.900Z`) and an RFC 2822 entry (`Mon, 23 Nov 2026 11:04:22 GMT`)
- **WHEN** `fetch_atom_entries` runs
- **THEN** the ISO-8601 entry retains its microsecond precision in `published_at`
- **AND** the RFC 2822 entry falls back to `published_parsed` and is included in the returned map

#### Scenario: Skip entry whose URL path cannot be normalized
- **GIVEN** a valid Atom feed containing an entry whose `<link>` URL resolves to root `"/"` alongside a valid article entry
- **WHEN** `fetch_atom_entries` runs
- **THEN** the root-only entry is skipped with a warning and the valid article entry is still returned

<!-- @trace
source: refactor-fetcher-layer
updated: 2026-12-31
code:
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/atom.py
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/popular_article_result.py
tests:
  - tests/test_atom_fetcher.py
  - tests/test_popular_article_result_model.py
  - tests/test_popular_articles.py
-->