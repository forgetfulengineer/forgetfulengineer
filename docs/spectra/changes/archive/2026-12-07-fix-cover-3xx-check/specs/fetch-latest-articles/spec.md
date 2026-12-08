## MODIFIED Requirements

### Requirement: Resolve and verify article cover image
For each of the selected top-5 articles (after sorting and deduplication), the fetcher SHALL derive the candidate cover URL as `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` where `<slug>` is the final non-empty path segment of `url`, verify loadability via `httpx` (`HEAD` with redirects followed, falling back to streaming `GET` on `405`), treat only HTTP `2xx` (`200 <= status_code < 300`) responses as valid cover availability, retry transient failures and unfollowed `3xx` responses (timeouts, transport errors, `5xx`, `429`, `3xx`) up to 3 total attempts, and fall back to `https://forgetfulengineer.github.io/img/og_image.png` immediately on `404`/`410` (or other non-`429` `4xx`) or empty slug or after 3 failed attempts.

#### Scenario: Cover image loads successfully via HEAD
- **GIVEN** an article URL `https://forgetfulengineer.github.io/Backend/Linux/Understanding-Data-Redirection/` and a `200 OK` `HEAD` response for `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` is set to `https://forgetfulengineer.github.io/gallery/covers/Understanding-Data-Redirection.webp`

#### Scenario: Cover image HEAD returns 405 and GET succeeds
- **GIVEN** a `405 Method Not Allowed` `HEAD` response followed by a `200 OK` streaming `GET` response for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` is set to the candidate `.webp` URL

#### Scenario: Cover image returns 404 without unnecessary retries
- **GIVEN** a `404 Not Found` response for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher falls back immediately to `https://forgetfulengineer.github.io/img/og_image.png` on the first attempt without retrying 3 times

#### Scenario: Cover image retries transient errors up to 3 times
- **GIVEN** transient failures (such as timeout or `503`) on the first 2 attempts
- **WHEN** the 3rd attempt returns `200 OK`
- **THEN** `cover` is set to the candidate `.webp` URL

#### Scenario: Cover image falls back after 3 failed attempts
- **GIVEN** transient failures on all 3 attempts for the candidate cover URL
- **WHEN** the fetcher resolves `cover`
- **THEN** `cover` falls back to `https://forgetfulengineer.github.io/img/og_image.png` without failing the article fetch

#### Scenario: Unfollowed 3xx cover response retries and falls back
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on all 3 attempts
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher does NOT accept the `3xx` response as valid, retries up to 3 total attempts, and falls back to `https://forgetfulengineer.github.io/img/og_image.png`

#### Scenario: Unfollowed 3xx cover response recovers on retry
- **GIVEN** a candidate cover URL returning `302 Found` without a `Location` header on the first attempt and `200 OK` on the retry attempt
- **WHEN** the fetcher resolves `cover`
- **THEN** the fetcher retries and sets `cover` to the candidate `.webp` URL
