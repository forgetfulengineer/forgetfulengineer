## ADDED Requirements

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

### Requirement: Reject non-finite Popular API timeout before requests

The Popular API fetcher SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. It SHALL raise ValueError for NaN, positive infinity, negative infinity, zero, and negative values.

#### Scenario: Reject invalid Popular API timeout before request

- **GIVEN** fetch_popular_articles receives NaN, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the fetcher is called with an HTTP client
- **THEN** it raises ValueError before sending an HTTP request
