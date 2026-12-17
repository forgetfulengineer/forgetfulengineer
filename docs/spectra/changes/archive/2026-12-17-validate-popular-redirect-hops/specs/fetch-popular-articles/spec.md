## MODIFIED Requirements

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
