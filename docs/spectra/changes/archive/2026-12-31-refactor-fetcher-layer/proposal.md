## Summary

將 `src/github_profile/fetchers/` 收斂為三個單一職責的純來源 fetcher：`atom.py` 改為單次抓取完整 Atom 快照的 `fetch_atom_entries()` 與公開的 `resolve_cover_url()`，並移除過渡期的跨來源協調層 `popular_articles.py` 與 `popular_article_result.py`。

## Motivation

目前的 fetcher 層在歷次變更疊加後出現明顯的重複抓取與分層混淆：

1. `src/github_profile/fetchers/atom.py` 同時維護 `fetch_latest_articles()` 與 `fetch_articles_by_paths()` 兩個公開入口，兩者各自呼叫 `_fetch_parsed_feed()`、`_parse_entry()` 與 `_resolve_cover_url()`，無法在單次流程中共用同一份 Atom 快照，也容易在重疊文章上重複執行封面 `HEAD`/`GET` 檢查。
2. `src/github_profile/fetchers/popular_articles.py` 本質上是「Atom 優先 + Algolia 補全」的跨來源協調器，卻置於 `fetchers/` 之下，且內部強制再呼叫一次 `fetch_articles_by_paths()`，導致後續 `generate-content-json` 若要單次抓取 Atom 勢必產生雙軌協調路徑。
3. 目前功能尚未上線、沒有外部呼叫端，是趁早進行破壞性重構並建立乾淨模組邊界的最佳時機。

## Proposed Solution

- 將 `src/github_profile/fetchers/atom.py` 內部 `_ParsedEntry` 改為公開的凍結資料類別 `ParsedAtomEntry`（保留 `title`、`url`、`published_at: datetime`、`categories`、`tags`）。
- 移除 `fetch_latest_articles()` 與 `fetch_articles_by_paths()`，統一收斂為 `fetch_atom_entries(feed_url=DEFAULT_ATOM_FEED_URL, *, client=None, timeout=10.0) -> dict[str, ParsedAtomEntry]`：
  - 單次抓取並解析完整 Atom Feed，維持既有 `FeedParseError`、URL 遮罩、UTF-8 / `Content-Location`、`scheme` 分類與正有限 `timeout` 驗證契約。
  - 以 `normalize_popular_path()` 產生的 canonical path 作為鍵值；重複 path 時保留 `published_at` 最新者，時間相同時保留先出現者。
  - 不在抓取階段提前執行封面檢查。
- 將 `_resolve_cover_url()` 提升為公開函式 `resolve_cover_url(article_url, *, client, max_attempts=DEFAULT_COVER_MAX_ATTEMPTS) -> str`，保留既有 `HEAD`/`405` fallback `GET`、`3xx` 視同失敗重試、最多 3 次重試與預設封面 fallback 契約。
- 移除 `src/github_profile/fetchers/popular_articles.py`、`src/github_profile/models/popular_article_result.py` 及其對應測試與匯出。
- **過渡狀態與風險說明**：移除 `popular_articles.py` 後，專案會**暫時沒有「Atom 優先 + Algolia 補全」的協調器**，直到後續的 `generate-content-json` 變更才會在新協調模組補回此流程。由於目前功能尚未上線且無外部呼叫端，只要本變更完成後 Ruff 與 Pytest 測試全數通過，此過渡狀態可安全接受。

## Impact

- Affected specs: `fetch-latest-articles`, `fetch-popular-articles`
- Affected code:
  - Modified:
    - `src/github_profile/fetchers/atom.py`
    - `src/github_profile/fetchers/__init__.py`
    - `src/github_profile/models/__init__.py`
    - `tests/test_atom_fetcher.py`
  - New: none
  - Removed:
    - `src/github_profile/fetchers/popular_articles.py`
    - `src/github_profile/models/popular_article_result.py`
    - `tests/test_popular_articles.py`
    - `tests/test_popular_article_result_model.py`

