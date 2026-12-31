## MODIFIED Requirements

### Requirement: Resolve and verify article cover image
The public `resolve_cover_url(article_url, *, client, max_attempts=3)` function SHALL derive the candidate cover URL as `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` where `<slug>` is the final non-empty path segment of `article_url`, verify loadability via the supplied `httpx.Client` (`HEAD` with redirects followed, falling back to streaming `GET` on `405`), treat only HTTP `2xx` (`200 <= status_code < 300`) responses as valid cover availability, retry transient failures and unfollowed `3xx` responses (timeouts, transport errors, `5xx`, `429`, `3xx`) up to `max_attempts` total attempts, and fall back to `https://forgetfulengineer.github.io/img/og_image.png` immediately on `404`/`410` (or other non-`429` `4xx`), empty slug, or syntactically malformed `article_url` (such as one raising `ValueError` during URL parsing) without issuing any HTTP request, or after `max_attempts` failed attempts.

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

#### Scenario: Malformed article URL falls back without HTTP request
- **GIVEN** a syntactically malformed `article_url` such as `http://[::1` that raises `ValueError` during URL parsing
- **WHEN** `resolve_cover_url` is called
- **THEN** it does NOT raise an exception, issues zero HTTP requests, and returns `https://forgetfulengineer.github.io/img/og_image.png`

### Requirement: Deduplicate Atom entries into canonical path map
`fetch_atom_entries` SHALL retrieve the Atom feed once without performing cover image HTTP checks, parse each valid entry into a frozen `ParsedAtomEntry` (preserving `title`, `url`, full UTC naive `published_at: datetime`, `categories`, and `tags`), and return a `dict[str, ParsedAtomEntry]` keyed by the canonical `/<segments>/` path returned by `normalize_popular_path(urlsplit(str(entry.url)).path)`. Entries whose URL path cannot be normalized SHALL be logged with a warning and skipped without failing valid entries. When warning logs reference an entry URL (for missing/invalid `published`, `Article` `ValidationError`, or non-normalizable URL path), the fetcher SHALL redact userinfo, query, and fragment via `_sanitize_url_for_error()` (or `<redacted URL>` when unparseable), preserve missing/blank `link` values as distinguishable, and omit `input_value` from `ValidationError` warning summaries. When multiple valid entries resolve to the same canonical path, the fetcher SHALL retain the entry with the latest `published_at` timestamp; when duplicate entries share identical `published_at` timestamps, it SHALL preserve the first-appearing entry in feed order.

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

#### Scenario: Warning logs redact entry URL secrets and ValidationError input values
- **GIVEN** an Atom feed containing entries with sensitive URL components (`user`, `secret`, `token=abc`, `frag`) that hit a non-normalizable URL path, an invalid `published` timestamp, or an `Article` `ValidationError`
- **WHEN** `fetch_atom_entries` runs
- **THEN** those entries are skipped and the emitted warning logs do NOT contain `user`, `secret`, `token=abc`, or `frag`
- **AND** valid entries in the same feed are still returned

##### Example: Warning log redaction cases
| Trigger | Entry `<link>` | Forbidden substrings in warning log |
| --- | --- | --- |
| Non-normalizable path | `https://user:secret@example.com/?token=abc#frag` | `user`, `secret`, `token=abc`, `frag` |
| Invalid `published` | `https://user:secret@example.com/post/?token=abc#frag` | `user`, `secret`, `token=abc`, `frag` |
| `Article` `ValidationError` | `https://user:secret@example.com:bad/post/?token=abc#frag` | `user`, `secret`, `token=abc`, `frag` |
