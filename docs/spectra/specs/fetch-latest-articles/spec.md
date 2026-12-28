# fetch-latest-articles Specification

## Purpose

Fetches, parses, normalizes, validates, deduplicates, resolves cover images, and sorts the latest 5 articles from the configured Atom feed into unified `Article` models for downstream storage and Profile README generation.

## Requirements

### Requirement: Fetch Atom feed over HTTP
The fetcher SHALL retrieve the Atom feed from the configured URL (defaulting to `https://forgetfulengineer.github.io/atom.xml`) using `httpx` and following HTTP redirects (`follow_redirects=True`), accepting an optional injected `httpx.Client` for reuse and testability. The fetcher SHALL pass raw response bytes (`response.content`) together with normalized `response_headers` carrying an absolute `content-location` base URI to `feedparser.parse` so non-XML payloads are never interpreted as file paths or URLs, XML encoding declarations are honored, and relative entry `<link>` values resolve against the base URI. When the HTTP response includes a non-whitespace `Content-Location` header, `response_headers` SHALL resolve that header value to an absolute URI against the final response URL and use it as `content-location`; when `Content-Location` is absent or whitespace-only, `response_headers` SHALL fall back to the final response URL as `content-location` (while XML `xml:base` remains honored by `feedparser` per RFC 3986). When the HTTP response omits `Content-Type` (or provides an empty/whitespace-only value), `response_headers` SHALL default `content-type` to `application/xml` without a `charset` parameter so payloads lacking an XML encoding declaration decode as UTF-8 rather than `iso-8859-1` while XML encoding declarations remain respected. The fetcher SHALL raise `FeedParseError` on unparseable or incomplete feed payloads—whenever `feedparser` flags `bozo` with an exception other than `NonXMLContentType`, or lacks `version`, even when `parsed.entries` is non-empty—so downstream callers never mistake a failed or truncated fetch for a complete or empty feed. When `bozo_exception` is `feedparser.NonXMLContentType` and `version` is present, parsing SHALL continue. In `FeedParseError` messages, the fetcher SHALL include only the configured feed URL's safe scheme, host (with brackets for IPv6), port, and path, omitting userinfo, query, and fragment; if the URL cannot be safely parsed for display, the fetcher SHALL use the fixed placeholder `<redacted URL>` and SHALL NOT expose the raw URL. The fetcher SHALL raise an explicit error on HTTP errors, timeouts, or connection failures.

#### Scenario: Successful HTTP 200 fetch and parse
- **GIVEN** an HTTP client returning `200 OK` with a valid Atom XML payload
- **WHEN** the Atom fetcher runs
- **THEN** the response body is parsed via `feedparser` and returned as validated `Article` instances

#### Scenario: Follow an HTTP redirect to the Atom feed
- **GIVEN** an HTTP client returning a `301` or `302` redirect from the configured feed URL to a valid Atom feed response
- **WHEN** the Atom fetcher runs
- **THEN** it requests the redirect target and parses the final response body into validated `Article` instances

#### Scenario: Non-UTF-8 XML decoded via XML declaration
- **GIVEN** an HTTP client returning `200 OK` with raw XML bytes declaring a non-UTF-8 encoding (such as `iso-8859-1`) and no charset in the HTTP `Content-Type` header
- **WHEN** the Atom fetcher runs
- **THEN** `feedparser` decodes the bytes using the XML encoding declaration and returns validated `Article` instances without mojibake

#### Scenario: UTF-8 feed without Content-Type header or XML declaration
- **GIVEN** an HTTP client returning `200 OK` with no `Content-Type` header and raw UTF-8 Atom XML bytes containing non-ASCII characters (such as Traditional Chinese) without an `<?xml ...?>` declaration
- **WHEN** the Atom fetcher runs
- **THEN** `response_headers` defaults `content-type` to `application/xml` without a `charset` parameter, `feedparser` decodes the payload as UTF-8, and the returned `Article` fields preserve the original UTF-8 text without mojibake

#### Scenario: Relative entry link resolved against final response URL
- **GIVEN** an HTTP client returning `200 OK` for `https://forgetfulengineer.github.io/atom.xml` with no `Content-Location` header (or only a whitespace-only `Content-Location` value) and an Atom entry containing a relative `<link href="/posts/hello/"/>` and no `xml:base`
- **WHEN** the Atom fetcher runs
- **THEN** the resolved `Article.url` is `https://forgetfulengineer.github.io/posts/hello/`

#### Scenario: Relative entry link resolved against Content-Location header
- **GIVEN** an HTTP client returning `200 OK` with a non-whitespace `Content-Location` header and an Atom entry containing a relative `<link>` and no `xml:base`
- **WHEN** the Atom fetcher runs
- **THEN** `Content-Location` is resolved to an absolute URI against the final response URL and used as the base URI for `<link>`, taking precedence over the final response URL

##### Example: Relative and absolute Content-Location base resolution
| Final Response URL | Content-Location Header | Entry `<link>` | Expected `Article.url` |
| --- | --- | --- | --- |
| `https://forgetfulengineer.github.io/feeds/atom.xml` | `/blog/atom.xml` | `posts/hello/` | `https://forgetfulengineer.github.io/blog/posts/hello/` |
| `https://forgetfulengineer.github.io/feeds/atom.xml` | `https://cdn.example.com/blog/atom.xml` | `posts/hello/` | `https://cdn.example.com/blog/posts/hello/` |

#### Scenario: HTTP error response
- **GIVEN** an HTTP client returning a non-2xx status code (such as `404` or `500`)
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher raises an HTTP status error without returning partial or empty data

#### Scenario: Request timeout or connection failure
- **GIVEN** an HTTP client raising a timeout or network transport exception
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher propagates or wraps the transport error explicitly

#### Scenario: Malformed or non-feed XML payload
- **GIVEN** an HTTP client returning `200 OK` with invalid XML, non-`<`-prefixed plain text, or non-Atom/non-RSS content where `feedparser` flags a fatal `bozo` error or lacks `version` and yields no valid feed entries
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher raises `FeedParseError` without attempting external URL or local file reads

#### Scenario: Bozo or versionless feed with partial entries is rejected
- **GIVEN** an HTTP client returning `200 OK` with malformed XML where `feedparser` flags `bozo` with an exception other than `NonXMLContentType` (or lacks `version`) and still returns one or more `<entry>` elements (whether valid or invalid)
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher raises `FeedParseError` instead of returning partial entries or an empty list

#### Scenario: NonXMLContentType feed with valid version continues parsing
- **GIVEN** an HTTP client returning `200 OK` with a non-XML `Content-Type` header (such as `text/plain`) and a well-formed Atom XML body for which `feedparser` sets `bozo_exception` to `NonXMLContentType` and sets `version`
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher does not raise `FeedParseError` and returns validated `Article` instances

#### Scenario: Feed parse error redacts URL secrets and malformed URLs
- **GIVEN** an HTTP client returning a malformed Atom payload for `https://user:secret@example.com:8443/atom.xml?token=abc#frag` or a malformed feed URL such as `https://user:secret@example.com:bad/atom.xml?token=abc`
- **WHEN** the Atom fetcher raises `FeedParseError`
- **THEN** for the valid URL, the exception message contains `https://example.com:8443/atom.xml` and excludes `user`, `secret`, `token=abc`, and `frag`
- **AND** for the malformed URL, the exception message contains `<redacted URL>` and excludes the raw URL

#### Scenario: Valid empty Atom feed returns empty list
- **GIVEN** an HTTP client returning `200 OK` with a well-formed Atom `<feed>` document (`bozo` is false and `version` is present) containing zero `<entry>` elements
- **WHEN** the Atom fetcher runs
- **THEN** the fetcher returns `[]`


<!-- @trace
source: reject-incomplete-atom-feed
updated: 2026-12-27
code:
  - src/github_profile/fetchers/atom.py
tests:
  - tests/test_atom_fetcher.py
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
- **THEN** the entry is excluded from the returned list and `updated` or current time is NOT substituted

#### Scenario: Missing or invalid required fields
- **GIVEN** an Atom entry missing `title` or `link.href`, or containing an invalid URL or cover URL
- **WHEN** the fetcher or model validates `Article`
- **THEN** invalid entries are excluded without crashing valid entries in the same feed, and direct invalid `Article` instantiation raises `ValidationError`

#### Scenario: Missing optional categories and tags
- **GIVEN** an Atom entry with valid `title`, `link.href`, `cover`, and `published`, and no `category` elements
- **WHEN** the fetcher builds the `Article`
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
For each of the selected top-5 articles (after sorting and deduplication), the fetcher SHALL derive the candidate cover URL as `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` where `<slug>` is the final non-empty path segment of `url`, verify loadability via `httpx` (`HEAD` with redirects followed, falling back to streaming `GET` on `405`), treat only HTTP `2xx` (`200 <= status_code < 300`) responses as valid cover availability, retry transient failures and unfollowed `3xx` responses (timeouts, transport errors, `5xx`, `429`, `3xx`) up to 3 total attempts, and fall back to `https://forgetfulengineer.github.io/img/og_image.png` immediately on `404`/`410` (or other non-`429` `4xx`) or empty slug or after 3 failed attempts.

#### Scenario: Cover image loads successfully via HEAD
- **GIVEN** an article URL `https://forgetfulengineer.github.io/Backend/Linux/Understanding-Data-Redirection/` and a `200 OK` `HEAD` response for `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` is set to `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`

#### Scenario: Cover image HEAD returns 405 and GET succeeds
- **GIVEN** a `405 Method Not Allowed` `HEAD` response followed by a `200 OK` streaming `GET` response for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` is set to the candidate `.webp` URL

#### Scenario: Cover image returns 404 without unnecessary retries
- **GIVEN** a `404 Not Found` response for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher falls back immediately to `https://forgetfulengineer.github.io/img/og_image.png` on the first attempt without retrying 3 times

#### Scenario: Cover image retries transient errors up to 3 times
- **GIVEN** transient failures (such as timeout or `503`) on the first 2 attempts
- **WHEN** the 3rd attempt returns `200 OK`
- **THEN** `cover` is set to the candidate `.webp` URL

#### Scenario: Cover image falls back after 3 failed attempts
- **GIVEN** transient failures on all 3 attempts for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` falls back to `https://forgetfulengineer.github.io/img/og_image.png` without failing the article fetch

#### Scenario: Unfollowed 3xx cover response retries and falls back
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on all 3 attempts
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher does NOT accept the `3xx` response as valid, retries up to 3 total attempts, and falls back to `https://forgetfulengineer.github.io/img/og_image.png`

#### Scenario: Unfollowed 3xx cover response recovers on retry
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on the first attempt and `200 OK` on the retry attempt
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher retries and sets `cover` to the candidate `.webp` URL

<!-- @trace
source: fix-cover-3xx-check
updated: 2026-12-07
code:
  - src/github_profile/fetchers/atom.py
tests:
  - tests/test_atom_fetcher.py
-->

---
### Requirement: Reject non-finite latest Atom fetch timeout before requests

The latest Atom article fetcher SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. It SHALL raise ValueError for NaN, positive infinity, negative infinity, zero, and negative values.

#### Scenario: Reject invalid latest Atom timeout before request

- **GIVEN** fetch_latest_articles receives NaN, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the fetcher is called with an HTTP client
- **THEN** it raises ValueError before sending an HTTP request

<!-- @trace
source: enforce-finite-popular-fetch-timeouts
updated: 2026-12-24
code:
  - src/github_profile/fetchers/atom.py
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/fetchers/algolia.py
  - src/github_profile/fetchers/popular.py
tests:
  - tests/test_popular_fetcher.py
  - tests/test_algolia_fetcher.py
  - tests/test_atom_fetcher.py
  - tests/test_popular_articles.py
-->