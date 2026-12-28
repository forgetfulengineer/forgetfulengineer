## MODIFIED Requirements

### Requirement: Normalize Algolia metadata using the Article contract
The system SHALL decode HTML entities in title, preserve categories and tags arrays (defaulting missing arrays to empty lists), normalize permalink to a URL with a Path matching the Popular Path, and normalize cover to an absolute HTTP URL using the returned cover value. It SHALL support relative and absolute cover URLs and SHALL NOT derive a cover filename from slug. It SHALL convert the Algolia date Unix-seconds value to the existing Article.published UTC date without changing the Article model or timestamp precision contract. It SHALL exclude objectID and descriptionStrip from Article. A hit with a missing or invalid required Article field SHALL NOT be accepted. For categories and tags, the system SHALL default only absent fields to empty lists and SHALL pass present values unchanged to Article validation. A present value rejected by Article validation SHALL cause that hit to be rejected without affecting other hits.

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

#### Scenario: Preserve supplied string lists
- **GIVEN** an exact hit with categories ["Engineering"] and tags ["Python", "API"]
- **WHEN** the system builds an Article
- **THEN** the Article retains both lists in order

#### Scenario: Reject invalid supplied category or tag values
- **GIVEN** an exact hit with either categories or tags set to an empty string, 0, false, null, an empty object, or ["valid", 123]
- **WHEN** the system validates the hit
- **THEN** resolve_algolia_record returns None for that hit
- **AND** other valid hits remain independently resolvable
