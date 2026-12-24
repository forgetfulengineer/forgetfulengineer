## MODIFIED Requirements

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

