## MODIFIED Requirements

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
