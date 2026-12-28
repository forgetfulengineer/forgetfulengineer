## MODIFIED Requirements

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
