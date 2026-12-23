## ADDED Requirements

### Requirement: Enrich monthly popular articles from Atom before Algolia
The system SHALL preserve the Popular API monthly order and rank while resolving each article's metadata from the complete Atom Feed first. The system SHALL only query Algolia for Popular Paths absent from the complete Atom Feed. The system SHALL return a result for every PopularArticle with path, rank, article (a validated Article or null), and metadata_source ("atom", "algolia", or "fallback"). Atom and Algolia results SHALL use the existing Article contract, including published as a UTC date. Unresolved results SHALL retain path and rank, set article to null, and use metadata_source "fallback". Popular API pageviews SHALL NOT be included in the result model.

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

#### Scenario: Preserve an unresolved Popular Path
- **GIVEN** a monthly PopularArticle Path absent from Atom and Algolia returns no exactly matching hit
- **WHEN** the popular metadata integration resolves the monthly list
- **THEN** the result retains the Path and rank, has article set to null, and has metadata_source "fallback"

### Requirement: Search Algolia with bounded Multi-Queries batches
The Algolia fetcher SHALL use HTTPX to send POST requests to https://7ZUL91XZER-dsn.algolia.net/1/indexes/*/queries with X-Algolia-Application-Id, X-Algolia-API-Key, and JSON content type headers. It SHALL read the API key only from the process environment variable ALGOLIA_SEARCH_API_KEY and SHALL NOT log the key or request headers. If the variable is unset or empty, it SHALL raise an integration-level configuration error before sending a request. The fetcher SHALL NOT read a .env file directly. Each missing Path SHALL produce one operation with indexName "Forgetful engineer", the Path's final segment as query, and top-level search parameters hitsPerPage 5, restrictSearchableAttributes ["slug"], and attributesToRetrieve ["title", "permalink", "slug", "categories", "tags", "cover", "date"] in the same request object as indexName and query. A request SHALL contain at most 50 operations. The fetcher SHALL preserve operation-to-response correspondence and SHALL NOT send a request when there are no missing Paths.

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

### Requirement: Accept only a unique exact Algolia record match
The system SHALL accept an Algolia hit only when its slug exactly equals the slug derived from the Popular Path and the normalized Path from permalink exactly equals the Popular Path, preserving Path case. It SHALL accept metadata only when exactly one hit satisfies both checks. It SHALL reject non-matching hits and SHALL treat zero exact hits as unresolved and multiple exact hits as a per-article data anomaly. The system SHALL NOT select the first hit solely by result order.

#### Scenario: Accept one hit matching both slug and permalink Path
- **GIVEN** Popular Path "/Other/analyzing-five-cloud-service-models/"
- **AND** an Algolia response contains exactly one hit with slug "analyzing-five-cloud-service-models" and permalink "https://forgetfulengineer.github.io/Other/analyzing-five-cloud-service-models/"
- **WHEN** the system validates the hits
- **THEN** it accepts that hit and labels metadata_source "algolia"

#### Scenario: Reject case-different permalink Path
- **GIVEN** Popular Path "/Other/Case-Sensitive/"
- **AND** an Algolia hit has the expected slug but permalink Path "/other/Case-Sensitive/"
- **WHEN** the system validates the hit
- **THEN** it rejects the hit because the normalized permalink Path does not exactly match the Popular Path

#### Scenario: Mark multiple exact hits as a data anomaly
- **GIVEN** an Algolia operation returns two hits whose slug and normalized permalink Path both exactly match the Popular Path
- **WHEN** the system validates the hits
- **THEN** it accepts neither hit and returns that Popular Path as unresolved

### Requirement: Normalize Algolia metadata using the Article contract
The system SHALL decode HTML entities in title, preserve categories and tags arrays (defaulting missing arrays to empty lists), normalize permalink to a URL with a Path matching the Popular Path, and normalize cover to an absolute HTTP URL using the returned cover value. It SHALL support relative and absolute cover URLs and SHALL NOT derive a cover filename from slug. It SHALL convert the Algolia date Unix-seconds value to the existing Article.published UTC date without changing the Article model or timestamp precision contract. It SHALL exclude objectID and descriptionStrip from Article. A hit with a missing or invalid required Article field SHALL NOT be accepted.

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

### Requirement: Classify Algolia transport and response failures
The Algolia fetcher SHALL use a positive finite request timeout and SHALL retry connection errors, timeouts, HTTP 429, and HTTP 5xx for a maximum of three total attempts. For HTTP 429 it SHALL honor a valid Retry-After value. It SHALL NOT retry authentication, authorization, or other non-transient 4xx errors. It SHALL raise an integration-level error for 401, 403, invalid JSON, an invalid overall response schema, or exhausted transient retries; these failures SHALL NOT be converted into unresolved article results. A malformed or non-matching individual hit SHALL affect only its corresponding article when the overall response is valid.

#### Scenario: Retry a transient failure a finite number of times
- **GIVEN** Algolia returns HTTP 503 for the first two attempts and HTTP 200 with a valid response on the third attempt
- **WHEN** the fetcher sends the batch
- **THEN** it returns the response mapped to the submitted operations
- **AND** it sends no more than three total attempts

#### Scenario: Honor Retry-After on HTTP 429
- **GIVEN** Algolia returns HTTP 429 with a valid Retry-After header and then a valid HTTP 200 response
- **WHEN** the fetcher retries the batch
- **THEN** it waits for the Retry-After delay before the next attempt

#### Scenario: Surface authentication and permission errors without retry
- **GIVEN** Algolia returns HTTP 401 or 403
- **WHEN** the fetcher sends a batch
- **THEN** it raises an integration-level error without treating any article as absent or retrying the request

#### Scenario: Surface malformed batch response
- **GIVEN** Algolia returns invalid JSON or a response whose results array cannot be mapped to submitted operations
- **WHEN** the fetcher validates the batch response
- **THEN** it raises an integration-level error and does not report the batch as successfully resolved





#### Scenario: Use the API key supplied by the runtime environment
- **GIVEN** the process environment contains ALGOLIA_SEARCH_API_KEY, regardless of whether the value came from a local dotenv loader or a deployment environment
- **WHEN** the Algolia fetcher sends a request
- **THEN** it uses that value for X-Algolia-API-Key without reading a .env file

#### Scenario: Fail before sending a request when the API key is missing
- **GIVEN** ALGOLIA_SEARCH_API_KEY is unset or empty
- **WHEN** the Algolia fetcher starts a lookup
- **THEN** it raises an integration-level configuration error before sending an Algolia request
- **AND** it does not log an API key value

