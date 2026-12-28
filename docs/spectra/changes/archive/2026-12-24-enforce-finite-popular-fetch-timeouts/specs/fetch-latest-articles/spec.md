## ADDED Requirements

### Requirement: Reject non-finite latest Atom fetch timeout before requests

The latest Atom article fetcher SHALL reject a timeout that is not finite or is less than or equal to zero before sending any HTTP request. It SHALL raise ValueError for NaN, positive infinity, negative infinity, zero, and negative values.

#### Scenario: Reject invalid latest Atom timeout before request

- **GIVEN** fetch_latest_articles receives NaN, positive infinity, negative infinity, zero, or a negative timeout
- **WHEN** the fetcher is called with an HTTP client
- **THEN** it raises ValueError before sending an HTTP request
