## MODIFIED Requirements

### Requirement: Normalize and deduplicate article paths
The fetcher SHALL normalize each `data.month` item's `path` into a canonical `/<segments>/` format while preserving original character casing and path hierarchy. Normalization SHALL strip surrounding whitespace from the whole input, strip `?query` and `#fragment` components without stripping semicolon parameters (`;`) from path segments, decode percent-encoded characters via `unquote`, collapse repeated internal slashes, re-encode literal `?` and `#` characters within path segments as `%3F` and `%23`, and ensure a single leading `/` and trailing `/`. The fetcher SHALL reject non-string values, empty or root-only paths (`"/"`), full URLs and protocol-relative URLs (any input that has a URL scheme, any non-empty netloc, or a `//` prefix either before or after percent-decoding and whitespace stripping), path traversal segments (`"."` or `".."`), and decoded path segments containing any whitespace character. It SHALL log a warning and skip rejected entries. Whitespace in the query or fragment SHALL NOT cause rejection because those components are removed before path-segment validation. Duplicate entries that resolve to the same normalized `path` SHALL be deduplicated by keeping only the first occurrence.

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

