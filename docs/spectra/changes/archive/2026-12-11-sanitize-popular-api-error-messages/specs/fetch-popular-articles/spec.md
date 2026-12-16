## MODIFIED Requirements

### Requirement: Fetch Popular API over HTTP
The fetcher SHALL retrieve popular posts from the configured Popular API endpoint (defaulting to `https://forgetfulengineer-ga-data.netlify.app/api/popular-posts`) using `httpx`, accepting an optional injected `httpx.Client` for reuse and testability and creating a short-lived `httpx.Client(timeout=timeout)` when `client` is `None`. The fetcher SHALL validate `limit > 0` and `timeout > 0`, raising `ValueError` otherwise. On HTTP 200 responses, the fetcher SHALL parse the JSON payload, verify that the root value is an object with `code == "SUCCESS"`, `data` is an object, and `data.month` is a list. On non-200 responses, invalid JSON, unexpected payload structures, or `code != "SUCCESS"`, the fetcher SHALL raise `PopularApiError` without assuming optional error fields (`code`, `message`, `data`, `errors`) are present. For invalid JSON responses, the error message SHALL include only the configured URL's scheme, hostname (including port), and path, omitting userinfo, query, and fragment; if that URL cannot be safely parsed for display, it SHALL use a fixed redacted placeholder and SHALL NOT expose the raw URL. For non-200 JSON error bodies, non-empty string `code` and `message` fields SHALL be represented with `!r`, so embedded newline and carriage return characters appear escaped rather than as literal line breaks. On network connection failures or request timeouts, the fetcher SHALL propagate `httpx.RequestError`.

#### Scenario: Successful HTTP 200 fetch and parse
- **GIVEN** an HTTP client returning `200 OK` with `code == "SUCCESS"` and a valid `data.month` list
- **WHEN** `fetch_popular_articles` runs
- **THEN** it returns a list of validated `PopularArticle` instances

#### Scenario: Non-200 API error response with optional fields
- **GIVEN** an HTTP client returning a non-200 status (such as `404`, `403`, `405`, or `500`) with a JSON error body containing `code` and `message` (or omitting optional fields such as `errors` or `data`), or returning a non-JSON body
- **WHEN** `fetch_popular_articles` runs
- **THEN** it raises `PopularApiError` including the HTTP status code and any available API error `code`/`message`

#### Scenario: Business error code on HTTP 200 or malformed JSON payload
- **GIVEN** an HTTP client returning `200 OK` with `code != "SUCCESS"`, invalid JSON bytes, or a payload where `data` or `data.month` has an unexpected type
- **WHEN** `fetch_popular_articles` runs
- **THEN** it raises `PopularApiError` instead of returning an empty list

#### Scenario: Credential-bearing API URL omitted from invalid JSON errors
- **GIVEN** an HTTP client returning invalid JSON for `https://user:secret@example.com/api?token=abc#section`
- **WHEN** `fetch_popular_articles` raises `PopularApiError`
- **THEN** the exception message includes `https://example.com/api` and excludes `user`, `secret`, `token=abc`, and `section`
- **AND** if the URL cannot be safely parsed for display, the exception message excludes the raw URL

#### Scenario: Control characters in non-200 API fields are escaped
- **GIVEN** a non-200 JSON response with `code` equal to `ERR\nFAKE` and `message` equal to `bad\r\nline`
- **WHEN** `fetch_popular_articles` raises `PopularApiError`
- **THEN** the exception message includes the escaped representations `ERR\\nFAKE` and `bad\\r\\nline`
- **AND** the exception message contains no literal newline or carriage return from those fields

#### Scenario: Connection failure or timeout
- **GIVEN** an HTTP client raising `httpx.ConnectError` or `httpx.TimeoutException`
- **WHEN** `fetch_popular_articles` runs
- **THEN** the `httpx.RequestError` propagates to the caller
