## Problem

1. **Unicode 路徑無法在 Atom Feed 階段命中**：當 Popular API 回傳含有解碼後 Unicode 字元的熱門文章路徑（如 `/2025/01/01/中文/`），而 Atom Feed 中的對應 `<link>` 含有 percent-encoded Unicode URL（如 `/2025/01/01/%E4%B8%AD%E6%96%87/`）時，熱門文章協調器 `fetch_popular_article_results()` 無法命中 Atom metadata，導致不必要地 fallback 至 Algolia 甚至標記為 `fallback`。
2. **Atom Feed 重複 URL 保留舊版 metadata**：當 Atom Feed 出現多筆相同文章 URL 的 entry，且較舊的 entry 排在較新的 entry 之前時，`fetch_articles_by_paths()` 會固定保留先出現的舊 entry，回傳過時的 title、date、categories 與 tags。

## Root Cause

1. **路徑正規化不一致**：`PopularArticle.path` 已透過 `normalize_popular_path()` 正規化為解碼後的 `/<segments>/` 格式（保留大小寫、路徑階層，並將 `?` 與 `#` 編碼為 `%3F` 與 `%23`），但 `atom.py` 的 `_fetch_articles_by_paths()` 與 `popular_articles.py` 的 `atom_by_path` 直接使用 `urlparse(str(entry.url)).path` 與 `urlsplit(str(article.url)).path`，保留了 percent-encoded 形式，導致索引鍵與查找鍵不相等。
2. **重複 entry 未比較發布時間**：`_fetch_articles_by_paths()` 使用 `entries.setdefault(..., entry)` 建立索引，無條件保留第一筆出現的 entry，未比較 `_ParsedEntry.published_at`。

## Proposed Solution

本提案直接消除上述兩個根本原因（非僅止於症狀緩解）：

1. **統一 Canonical Path 正規化**：在 `atom.py` 與 `popular_articles.py` 複用 `popular.py` 的 `normalize_popular_path()`，對 Atom entry URL path、傳入 `fetch_articles_by_paths()` 的查詢 `paths` 以及協調器 `atom_by_path` 索引鍵進行相同的 canonical path 正規化後再比對與索引，同時維持 `Article.url` 原樣不變。
2. **以 `published_at` 選取最新重複項**：在 `_fetch_articles_by_paths()` 建立 canonical path 索引時，比較既有 entry 與新 entry 的完整 `published_at`（UTC `datetime`），僅當新 entry 的 `published_at` 嚴格大於既有 entry 時才替換，確保保留最新 metadata，並在時間相同時維持 Feed 先出現者的穩定順序。

## Success Criteria

- `pytest tests/test_atom_fetcher.py tests/test_popular_articles.py` 通過，涵蓋：
  - 熱門 `PopularArticle.path` 為 decoded Unicode、Atom entry URL 為 percent-encoded Unicode 時，協調器命中 `metadata_source == "atom"` 且不觸發 Algolia 查詢。
  - 路徑大小寫、路徑階層與 `%3F`／`%23` 保留字元處理行為與 `normalize_popular_path()` 一致。
  - Atom Feed 出現相同 canonical path 的重複 entry（舊 entry 在前、新 entry 在後）時，回傳新 entry 的 `title`、`published`（date）、`categories` 與 `tags`；若 `published_at` 相同則維持穩定順序。
  - 不同 canonical path 不會錯誤合併。
- 既有測試與 `ruff check` 全數通過，且 Popular API 排名與輸出順序不變。

## Impact

- Affected specs: fetch-popular-articles
- Affected code:
  - src/
    - Modified: `src/github_profile/fetchers/atom.py`, `src/github_profile/fetchers/popular_articles.py`
  - tests/
    - Modified: `tests/test_atom_fetcher.py`, `tests/test_popular_articles.py`
  - New: none
  - Removed: none
