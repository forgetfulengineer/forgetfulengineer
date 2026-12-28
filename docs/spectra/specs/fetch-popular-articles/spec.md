# fetch-popular-articles Specification

## Purpose

Fetches monthly popular article rankings from the Popular API, validates the response, normalizes and deduplicates article paths into canonical `/<segments>/` strings, and returns up to 5 `PopularArticle` models in original API order for downstream metadata enrichment.

## Requirements

### Requirement: Fetch Popular API over HTTP
The fetcher SHALL retrieve popular posts from the configured Popular API endpoint (defaulting to `https://forgetfulengineer-ga-data.netlify.app/api/popular-posts`) using `httpx` and following HTTP redirects one response at a time, validating each response before requesting its redirect target, accepting an optional injected `httpx.Client` for reuse and testability and creating a short-lived `httpx.Client(timeout=timeout)` when `client` is `None`. The fetcher SHALL validate `limit > 0` and `timeout > 0`, raising `ValueError` otherwise. The fetcher SHALL send `Accept-Encoding: identity` and SHALL reject a response with a `Content-Encoding` value other than `identity` before reading its body. It SHALL read the response body with undecoded raw response bytes and SHALL NOT accumulate more than 1 MiB (1,048,576 bytes). If `Content-Length` is a valid integer greater than 1 MiB, the fetcher SHALL raise `PopularApiError` before reading the body. If `Content-Length` is missing or invalid, the fetcher SHALL enforce the same limit against bytes yielded by raw response streaming; when the body would exceed 1 MiB, the fetcher SHALL stop reading and raise `PopularApiError` without adding the over-limit chunk to the accumulated body. The limit SHALL apply to both HTTP 200 and non-200 responses. On HTTP 200 responses within the limit, the fetcher SHALL parse the JSON payload, verify that the root value is an object with `code == "SUCCESS"`, `data` is an object, and `data.month` is a list. On non-200 responses within the limit, invalid JSON, unexpected payload structures, or `code != "SUCCESS"`, the fetcher SHALL raise `PopularApiError` without assuming optional error fields (`code`, `message`, `data`, `errors`) are present. Non-200 JSON error details SHALL be parsed only from the bounded response bytes. For invalid JSON responses, the error message SHALL include only the configured URL's scheme, hostname (including port), and path, omitting userinfo, query, and fragment; if that URL cannot be safely parsed for display, it SHALL use a fixed redacted placeholder and SHALL NOT expose the raw URL. For non-200 JSON error bodies, non-empty string `code` and `message` fields SHALL be represented with `!r`, so embedded newline and carriage return characters appear escaped rather than as literal line breaks. On network connection failures or request timeouts, the fetcher SHALL propagate `httpx.RequestError`.

#### Scenario: Successful HTTP 200 fetch and parse
- **GIVEN** an HTTP client returning `200 OK` with `code == "SUCCESS"` and a valid `data.month` list, no `Content-Encoding` or `Content-Encoding: identity`, and a raw response body at most 1 MiB
- **WHEN** `fetch_popular_articles` runs
- **THEN** it returns a list of validated `PopularArticle` instances

#### Scenario: Non-200 API error response with optional fields
- **GIVEN** an HTTP client returning a non-200 status (such as `404`, `403`, `405`, or `500`) with a JSON error body containing `code` and `message` (or omitting optional fields such as `errors` or `data`), or returning a non-JSON body, with no `Content-Encoding` or `Content-Encoding: identity` and a raw response body at most 1 MiB
- **WHEN** `fetch_popular_articles` runs
- **THEN** it raises `PopularApiError` including the HTTP status code and any available API error `code`/`message`

#### Scenario: Business error code on HTTP 200 or malformed JSON payload
- **GIVEN** an HTTP client returning `200 OK` with `code != "SUCCESS"`, invalid JSON bytes, or a payload where `data` or `data.month` has an unexpected type, with no `Content-Encoding` or `Content-Encoding: identity` and a raw response body at most 1 MiB
- **WHEN** `fetch_popular_articles` runs
- **THEN** it raises `PopularApiError` instead of returning an empty list

#### Scenario: Reject response with Content-Length above the limit
- **GIVEN** an HTTP response with a valid `Content-Length` greater than 1 MiB and no unsupported `Content-Encoding`
- **WHEN** `fetch_popular_articles` receives the response
- **THEN** it raises `PopularApiError` before reading the response body, for both HTTP 200 and non-200 statuses

#### Scenario: Reject streamed body above the limit without Content-Length
- **GIVEN** an HTTP response without a valid `Content-Length`, with no `Content-Encoding` or `Content-Encoding: identity`, whose raw streamed body exceeds 1 MiB
- **WHEN** `fetch_popular_articles` reads the response
- **THEN** it stops reading when the next raw chunk would exceed the limit and raises `PopularApiError` without parsing or retaining that over-limit chunk

#### Scenario: Reject compressed response before reading its body
- **GIVEN** an HTTP response with `Content-Encoding: gzip` or another value other than `identity`
- **WHEN** `fetch_popular_articles` receives the response headers
- **THEN** it raises `PopularApiError` without reading the response body

#### Scenario: Credential-bearing API URL omitted from invalid JSON errors
- **GIVEN** an HTTP client returning invalid JSON for `https://user:secret@example.com/api?token=abc#section` with no `Content-Encoding` or `Content-Encoding: identity` and a raw response body at most 1 MiB
- **WHEN** `fetch_popular_articles` raises `PopularApiError`
- **THEN** the exception message includes `https://example.com/api` and excludes `user`, `secret`, `token=abc`, and `section`
- **AND** if the URL cannot be safely parsed for display, the exception message excludes the raw URL

#### Scenario: Control characters in non-200 API fields are escaped
- **GIVEN** a non-200 JSON response with `code` equal to `ERR\nFAKE` and `message` equal to `bad\r\nline`, no `Content-Encoding` or `Content-Encoding: identity`, and a raw response body at most 1 MiB
- **WHEN** `fetch_popular_articles` raises `PopularApiError`
- **THEN** the exception message includes the escaped representations `ERR\\nFAKE` and `bad\\r\\nline`
- **AND** the exception message contains no literal newline or carriage return from those fields

#### Scenario: Connection failure or timeout
- **GIVEN** an HTTP client raising `httpx.ConnectError` or `httpx.TimeoutException`
- **WHEN** `fetch_popular_articles` runs
- **THEN** the `httpx.RequestError` propagates to the caller


#### Scenario: Follow a valid redirect after checking each response
- **GIVEN** an HTTP client returning a redirect response with a valid bounded identity-encoded body and a final `200 OK` Popular API payload with `code == "SUCCESS"`
- **WHEN** `fetch_popular_articles` runs
- **THEN** it checks and closes the redirect response before requesting its target, then returns validated `PopularArticle` instances from the final response

#### Scenario: Reject oversized Content-Length on an intermediate redirect response
- **GIVEN** an HTTP client returning a redirect response with a valid `Content-Length` greater than 1 MiB
- **WHEN** `fetch_popular_articles` receives that response
- **THEN** it raises `PopularApiError` before reading its body and does not request the redirect target

#### Scenario: Reject an oversized streamed intermediate redirect response
- **GIVEN** an HTTP client returning a redirect response without a valid `Content-Length` whose raw streamed body exceeds 1 MiB
- **WHEN** `fetch_popular_articles` reads that response
- **THEN** it raises `PopularApiError` without retaining the over-limit chunk and does not request the redirect target

#### Scenario: Reject unsupported encoding on an intermediate redirect response
- **GIVEN** an HTTP client returning a redirect response with `Content-Encoding: gzip`
- **WHEN** `fetch_popular_articles` receives its response headers
- **THEN** it raises `PopularApiError` without reading the body and does not request the redirect target

#### Scenario: Enforce configured redirect limit with HTTPX error semantics
- **GIVEN** an HTTP client returning more redirect responses than its configured `max_redirects`
- **WHEN** `fetch_popular_articles` processes the redirect chain
- **THEN** it raises `httpx.TooManyRedirects` and does not issue a request beyond the configured limit

#### Scenario: Close each redirect response before requesting the next hop
- **GIVEN** an HTTP client returning a valid bounded redirect response followed by a final valid response
- **WHEN** `fetch_popular_articles` follows the redirect
- **THEN** the redirect response is closed before the client sends the next request


<!-- @trace
source: validate-popular-redirect-hops
updated: 2026-12-17
code:
  - src/github_profile/fetchers/popular.py
tests:
  - tests/test_popular_fetcher.py
-->

---
### Requirement: Extract top monthly popular articles in original order
The fetcher SHALL read only `data.month` from the Popular API response, preserve the exact order returned by the API without re-sorting, ignore `data.allTime`, exclude `pageviews` from the output, skip invalid or duplicate entries, and return at most `limit` (default `5`) `PopularArticle` instances with contiguous `rank` values starting at `1`.

#### Scenario: Preserve API order, limit to 5, and assign 1-based contiguous rank
- **GIVEN** `data.month` containing more than 5 valid unique articles and `data.allTime` containing different articles
- **WHEN** `fetch_popular_articles` runs with default `limit=5`
- **THEN** it returns exactly the first 5 unique valid articles from `data.month` in their original API order with `rank` `1` through `5`, ignores `data.allTime`, and omits `pageviews`

##### Example: Top 5 extraction and contiguous ranking after skipping invalid/duplicate entries
- **GIVEN** `data.month` entries in order: `("/AI/post-1/", 10)`, `("", 50)`, `("AI/post-1", 40)`, `("/Backend/post-2/", 30)`, `("/Other/post-3/", 20)`, `("/AI/post-4/", 15)`, `("/AI/post-5/", 12)`, `("/AI/post-6/", 8)`
- **WHEN** `fetch_popular_articles` runs with `limit=5`
- **THEN** output is `PopularArticle(path="/AI/post-1/", rank=1)`, `PopularArticle(path="/Backend/post-2/", rank=2)`, `PopularArticle(path="/Other/post-3/", rank=3)`, `PopularArticle(path="/AI/post-4/", rank=4)`, `PopularArticle(path="/AI/post-5/", rank=5)`

#### Scenario: Empty monthly list returns empty list
- **GIVEN** an HTTP 200 `SUCCESS` response where `data.month` is `[]`
- **WHEN** `fetch_popular_articles` runs
- **THEN** it returns `[]`


<!-- @trace
source: fetch-popular-articles
updated: 2026-12-08
code:
  - src/github_profile/fetchers/__init__.py
  - src/github_profile/fetchers/popular.py
  - src/github_profile/models/__init__.py
  - src/github_profile/models/popular_article.py
tests:
  - tests/test_popular_article_model.py
  - tests/test_popular_fetcher.py
-->

---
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


<!-- @trace
source: fix-popular-path-normalization
updated: 2026-12-28
code:
  - src/github_profile/fetchers/popular.py
  - src/github_profile/fetchers/popular_articles.py
tests:
  - tests/test_algolia_fetcher.py
  - tests/test_atom_fetcher.py
  - tests/test_popular_articles.py
  - tests/test_popular_fetcher.py
-->

---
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

<!-- @trace
source: validate-popular-article-canonical-path
updated: 2026-12-16
code:
  - src/github_profile/models/popular_article.py
tests:
  - tests/test_popular_article_model.py
-->

---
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


<!-- @trace
source: validate-popular-article-result-state
updated: 2026-12-28
code:
  - src/github_profile/models/popular_article_result.py
tests:
  - tests/test_popular_article_result_model.py
-->

---
### Requirement: Search Algolia with bounded Multi-Queries batches
The Algolia fetcher SHALL use an independently configured HTTPX client to send POST requests to https://7ZUL91XZER-dsn.algolia.net/1/indexes/*/queries with X-Algolia-Application-Id, X-Algolia-API-Key, and JSON content type headers. The fetcher SHALL NOT apply authentication, default headers, cookies, or other client-level defaults from the HTTPX client supplied for Atom requests. The Algolia transport SHALL remain replaceable in tests without reusing the Atom client. It SHALL read the API key only from the process environment variable ALGOLIA_SEARCH_API_KEY and SHALL NOT log the key or request headers. If the variable is unset or empty, it SHALL raise an integration-level configuration error before sending a request. The fetcher SHALL NOT read a .env file directly. Each missing Path SHALL produce one operation with indexName "Forgetful engineer", the Path's final segment as query, and top-level search parameters hitsPerPage 5, restrictSearchableAttributes ["slug"], and attributesToRetrieve ["title", "permalink", "slug", "categories", "tags", "cover", "date"] in the same request object as indexName and query. A request SHALL contain at most 50 operations. The fetcher SHALL preserve operation-to-response correspondence and SHALL NOT send a request when there are no missing Paths.

#### Scenario: Send the specified slug-only Algolia operation
- **GIVEN** Popular Path "/Other/analyzing-five-cloud-service-models/" is absent from Atom
- **WHEN** the Algolia fetcher creates its operation
- **THEN** query is "analyzing-five-cloud-service-models"
- **AND** the same operation sets top-level restrictSearchableAttributes to ["slug"], attributesToRetrieve to the seven specified metadata fields, and hitsPerPage to 5
- **AND** the request uses the specified endpoint and authentication headers

#### Scenario: Split more than 50 operations into ordered batches
- **GIVEN** 51 Popular Paths are absent from Atom
- **WHEN** the Algolia fetcher sends Multi-Queries requests
- **THEN** it sends two HTTP requests containing 50 and 1 operations
- **AND** each response result maps to the originating Path in request order

#### Scenario: Skip Algolia when Atom resolved every Popular Path
- **GIVEN** every monthly Popular Path is present in the complete Atom Feed
- **WHEN** the integration resolves the monthly list
- **THEN** no Algolia HTTP request is sent

#### Scenario: Isolate Algolia from Atom client credentials and defaults
- **GIVEN** the Atom HTTPX client has Basic or Bearer authentication and sensitive default headers, and Algolia uses a replaceable test transport
- **WHEN** the integration sends an Algolia request for an Atom miss
- **THEN** the Algolia request contains only its required Algolia request headers and no Atom client authentication or sensitive default headers
- **AND** the Atom request continues to use the caller-supplied client


<!-- @trace
source: algolia-trust-boundary
updated: 2026-12-24
code:
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/fetchers/algolia.py
tests:
  - tests/test_popular_articles.py
  - tests/test_algolia_fetcher.py
-->

---
### Requirement: Accept only a unique exact Algolia record match
The system SHALL accept an Algolia hit only when its permalink is a valid HTTPS URL with no username or password, its hostname and effective port match the origin of SITE_BASE_URL, its slug exactly equals the slug derived from the Popular Path, and its normalized Path exactly equals the Popular Path, preserving Path case. It SHALL accept metadata only when exactly one hit satisfies all checks. It SHALL reject malformed URLs and non-matching hits and SHALL treat zero exact hits as unresolved and multiple exact hits as a per-article data anomaly. The system SHALL NOT select the first hit solely by result order.

#### Scenario: Accept one hit matching the expected HTTPS origin and path
- **GIVEN** Popular Path "/Other/analyzing-five-cloud-service-models/"
- **AND** an Algolia response contains exactly one hit with the expected slug and permalink "https://forgetfulengineer.github.io/Other/analyzing-five-cloud-service-models/"
- **WHEN** the system validates the hits
- **THEN** it accepts that hit and labels metadata_source "algolia"

#### Scenario: Reject same path on another host
- **GIVEN** Popular Path "/Other/analyzing-five-cloud-service-models/"
- **AND** an Algolia hit has the expected slug and same Path on a different HTTPS host
- **WHEN** the system validates the hit
- **THEN** it rejects the hit and keeps that Popular Path unresolved

#### Scenario: Reject non-HTTPS permalink
- **GIVEN** an Algolia hit has the expected slug and Path on the expected host but uses HTTP
- **WHEN** the system validates the hit
- **THEN** it rejects the hit and keeps that Popular Path unresolved

#### Scenario: Reject permalink with userinfo
- **GIVEN** an Algolia hit has the expected slug and Path and its HTTPS URL contains username or password userinfo
- **WHEN** the system validates the hit
- **THEN** it rejects the hit and keeps that Popular Path unresolved

#### Scenario: Reject non-default port
- **GIVEN** an Algolia hit has the expected slug and Path on the expected HTTPS host but uses a port other than the expected origin port
- **WHEN** the system validates the hit
- **THEN** it rejects the hit and keeps that Popular Path unresolved

#### Scenario: Reject malformed permalink
- **GIVEN** an Algolia hit has the expected slug and a permalink with malformed URL syntax or an invalid port
- **WHEN** the system validates the hit
- **THEN** it rejects the hit and keeps that Popular Path unresolved

#### Scenario: Reject case-different permalink Path
- **GIVEN** Popular Path "/Other/Case-Sensitive/"
- **AND** an Algolia hit has the expected slug and permalink Path "/other/Case-Sensitive/" on the expected HTTPS origin
- **WHEN** the system validates the hit
- **THEN** it rejects the hit because the normalized permalink Path does not exactly match the Popular Path

#### Scenario: Mark multiple exact hits as a data anomaly
- **GIVEN** an Algolia operation returns two hits whose origin, slug, and normalized permalink Path all exactly match the Popular Path
- **WHEN** the system validates the hits
- **THEN** it accepts neither hit and returns that Popular Path as unresolved


<!-- @trace
source: algolia-trust-boundary
updated: 2026-12-24
code:
  - src/github_profile/fetchers/popular_articles.py
  - src/github_profile/fetchers/algolia.py
tests:
  - tests/test_popular_articles.py
  - tests/test_algolia_fetcher.py
-->

---
### Requirement: Normalize Algolia metadata using the Article contract
The system SHALL decode HTML entities in title, preserve categories and tags arrays (defaulting missing arrays to empty lists), normalize permalink to a URL with a Path matching the Popular Path, and normalize cover to an absolute HTTP URL using the returned cover value. It SHALL support relative and absolute cover URLs and SHALL NOT derive a cover filename from slug. It SHALL convert the Algolia date Unix-seconds value to the existing Article.published UTC date without changing the Article model or timestamp precision contract. It SHALL exclude objectID and descriptionStrip from Article. A hit with a missing or invalid required Article field SHALL NOT be accepted. For categories and tags, the system SHALL default only absent fields to empty lists and SHALL pass present values unchanged to Article validation. A present value rejected by Article validation SHALL cause that hit to be rejected without affecting other hits.

#### Scenario: Normalize title, arrays, cover, and Unix date
- **GIVEN** an exact Algolia hit with title "&#91;Develop&#93; Cloud", missing categories and tags, cover "/gallery/covers/article.webp", and date 1774254117
- **WHEN** the system builds an Article
- **THEN** title is "[Develop] Cloud", categories and tags are empty lists, and cover is "https://forgetfulengineer.github.io/gallery/covers/article.webp"
- **AND** published equals the UTC calendar date represented by Unix timestamp 1774254117
- **AND** the Article contains neither objectID nor descriptionStrip

#### Scenario: Preserve an absolute cover URL
- **GIVEN** an exact Algolia hit with cover "https://cdn.example.com/covers/Article.webp"
- **WHEN** the system builds an Article
- **THEN** Article.cover remains "https://cdn.example.com/covers/Article.webp"

#### Scenario: Reject invalid Unix date or required metadata
- **GIVEN** an exact Algolia hit with a boolean date, invalid title, or missing required cover
- **WHEN** the system validates the hit
- **THEN** it rejects that hit and keeps the Popular Path unresolved

#### Scenario: Preserve supplied string lists
- **GIVEN** an exact hit with categories ["Engineering"] and tags ["Python", "API"]
- **WHEN** the system builds an Article
- **THEN** the Article retains both lists in order

#### Scenario: Reject invalid supplied category or tag values
- **GIVEN** an exact hit with either categories or tags set to an empty string, 0, false, null, an empty object, or ["valid", 123]
- **WHEN** the system validates the hit
- **THEN** resolve_algolia_record returns None for that hit
- **AND** other valid hits remain independently resolvable


<!-- @trace
source: fix-algolia-metadata-type-validation
updated: 2026-12-28
code:
  - src/github_profile/fetchers/algolia.py
tests:
  - tests/test_algolia_fetcher.py
-->

---
### Requirement: Classify Algolia transport and response failures
The Algolia fetcher SHALL use a positive finite request timeout and SHALL retry connection errors, timeouts, remote protocol disconnects, HTTP 429, and HTTP 5xx for a maximum of three total attempts. For HTTP 429 it SHALL honor a finite non-negative Retry-After value; a missing, invalid, NaN, or infinite value SHALL use the existing exponential backoff. It SHALL NOT retry authentication, authorization, other non-transient 4xx errors, or client-side protocol errors. It SHALL raise an integration-level error for 401, 403, invalid JSON, an invalid overall response schema, or exhausted transient retries; these failures SHALL NOT be converted into unresolved article results. A malformed or non-matching individual hit SHALL affect only its corresponding article when the overall response is valid.

#### Scenario: Retry a transient failure a finite number of times
- **GIVEN** Algolia returns HTTP 503 for the first two attempts and HTTP 200 with a valid response on the third attempt
- **WHEN** the fetcher sends the batch
- **THEN** it returns the response mapped to the submitted operations
- **AND** it sends no more than three total attempts

#### Scenario: Honor a finite Retry-After on HTTP 429
- **GIVEN** Algolia returns HTTP 429 with a finite non-negative Retry-After value and then a valid HTTP 200 response
- **WHEN** the fetcher retries the batch
- **THEN** it waits for the Retry-After delay before the next attempt

#### Scenario: Use exponential backoff for non-finite Retry-After values
- **GIVEN** Algolia returns HTTP 429 with Retry-After set to NaN or Infinity and then a valid HTTP 200 response
- **WHEN** the fetcher retries the batch
- **THEN** it waits for the existing exponential backoff delay before the next attempt

#### Scenario: Retry a remote protocol disconnect
- **GIVEN** the HTTP client raises httpx.RemoteProtocolError on an attempt and then returns HTTP 200 with a valid response within the three-attempt limit
- **WHEN** the fetcher sends the batch
- **THEN** it retries the request and returns the response mapped to the submitted operations

#### Scenario: Surface exhausted remote protocol disconnect retries
- **GIVEN** the HTTP client raises httpx.RemoteProtocolError on all three total attempts
- **WHEN** the fetcher sends the batch
- **THEN** it raises an integration-level error caused by the final protocol exception

#### Scenario: Surface authentication and permission errors without retry
- **GIVEN** Algolia returns HTTP 401 or 403
- **WHEN** the fetcher sends a batch
- **THEN** it raises an integration-level error without treating any article as absent or retrying the request

#### Scenario: Surface malformed batch response
- **GIVEN** Algolia returns invalid JSON or a response whose results array cannot be mapped to submitted operations
- **WHEN** the fetcher validates the batch response
- **THEN** it raises an integration-level error and does not report the batch as successfully resolved

#### Scenario: Do not retry a client-side protocol error
- **GIVEN** the HTTP client raises httpx.LocalProtocolError
- **WHEN** the fetcher sends the batch
- **THEN** it propagates the client-side protocol error after one request attempt

#### Scenario: Use the API key supplied by the runtime environment
- **GIVEN** the process environment contains ALGOLIA_SEARCH_API_KEY, regardless of whether the value came from a local dotenv loader or a deployment environment
- **WHEN** the Algolia fetcher sends a request
- **THEN** it uses that value for X-Algolia-API-Key without reading a .env file

#### Scenario: Fail before sending a request when the API key is missing
- **GIVEN** ALGOLIA_SEARCH_API_KEY is unset or empty
- **WHEN** the Algolia fetcher starts a lookup
- **THEN** it raises an integration-level configuration error before sending an Algolia request
- **AND** it does not log an API key value


<!-- @trace
source: retry-algolia-transient-errors
updated: 2026-12-24
code:
  - src/github_profile/fetchers/algolia.py
tests:
  - tests/test_algolia_fetcher.py
-->

---
### Requirement: Validate popular article resolution timeout before requests

The popular article coordinator and Atom fetcher SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. They SHALL raise ValueError for NaN, positive infinity, negative infinity, zero, and negative values. For a valid finite positive timeout, the coordinator SHALL pass the same value to the Atom fetcher and Algolia fetcher.

#### Scenario: Reject non-finite or non-positive timeout before Atom request

- **GIVEN** the coordinator or Atom fetcher receives NaN, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the function is called
- **THEN** it raises ValueError before sending an HTTP request

#### Scenario: Forward a valid timeout through the coordinator

- **GIVEN** the coordinator receives a finite positive timeout
- **WHEN** it invokes the Atom and Algolia fetchers
- **THEN** each fetcher receives the same timeout value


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

---
### Requirement: Apply the validated timeout to every Algolia request

The Algolia fetcher SHALL reject NaN, positive infinity, negative infinity, zero, and negative timeout values with AlgoliaConfigurationError before sending a request. For each Algolia HTTP request, including retries, it SHALL pass the finite positive timeout supplied to search_algolia_records as the request timeout. It SHALL retain its managed HTTPX client and transport injection behavior.

#### Scenario: Reject invalid Algolia timeout before request

- **GIVEN** search_algolia_records receives NaN, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the fetcher is called
- **THEN** it raises AlgoliaConfigurationError before sending an HTTP request

#### Scenario: Apply the supplied timeout to every Algolia attempt

- **GIVEN** search_algolia_records receives a finite positive timeout and the Algolia request requires one or more retries
- **WHEN** the fetcher sends each request attempt
- **THEN** every attempt uses the exact finite positive timeout supplied to the public function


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

---
### Requirement: Reject non-finite Popular API timeout before requests

The Popular API fetcher SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. It SHALL raise ValueError for NaN, positive infinity, negative infinity, zero, and negative values.

#### Scenario: Reject invalid Popular API timeout before request

- **GIVEN** fetch_popular_articles receives NaN, positive infinity, negative infinity, zero, or a negative timeout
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

---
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

<!-- @trace
source: fix-popular-path-normalization
updated: 2026-12-28
code:
  - src/github_profile/fetchers/popular.py
  - src/github_profile/fetchers/popular_articles.py
tests:
  - tests/test_algolia_fetcher.py
  - tests/test_atom_fetcher.py
  - tests/test_popular_articles.py
  - tests/test_popular_fetcher.py
-->