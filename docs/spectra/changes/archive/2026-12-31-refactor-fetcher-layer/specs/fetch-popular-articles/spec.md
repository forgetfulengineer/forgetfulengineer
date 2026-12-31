## REMOVED Requirements

### Requirement: Enrich monthly popular articles from Atom before Algolia
**Reason**: The transitional cross-source coordinator (`src/github_profile/fetchers/popular_articles.py`) and result model (`src/github_profile/models/popular_article_result.py`) are removed so `fetchers/` contains only single-source fetchers. Until the follow-up `generate-content-json` change restores coordination in a dedicated content builder module, the repository intentionally has no Atom-first + Algolia-fallback coordinator.
**Migration**: Implement the Atom-first + Algolia-fallback orchestration in the follow-up `generate-content-json` change using `fetch_atom_entries()`, `fetch_popular_articles()`, `search_algolia_records()`, `resolve_algolia_record()`, and `resolve_cover_url()`.

### Requirement: Validate popular article resolution timeout before requests
**Reason**: The coordinator (`fetch_popular_article_results`) and `fetch_articles_by_paths` are removed in this refactor.
**Migration**: `fetch_atom_entries()` (in `fetch-latest-articles`), `fetch_popular_articles()`, and `search_algolia_records()` each retain their own finite positive timeout validation.

### Requirement: Canonicalize Atom Feed paths and select newest duplicate
**Reason**: Atom feed canonical-path deduplication is now specified once under `fetch-latest-articles` (`Deduplicate Atom entries into canonical path map`) rather than duplicated under the removed popular-article coordinator.
**Migration**: Downstream callers rely on `fetch_atom_entries()` returning a canonical-path-keyed `dict[str, ParsedAtomEntry]` with newest-`published_at` and first-seen tie-breaking rules.

