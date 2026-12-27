## Problem

當 Atom parser（`feedparser`）回報 Feed parse error（非 `NonXMLContentType` 的 `bozo=True`，或缺少 `version`）但仍部分解析出 `<entry>` 時：

1. `_fetch_articles_by_paths()` 與 `_fetch_and_build_articles()` 目前都不會拋出 `FeedParseError`，而是把部分解析的 entries 當成完整 Feed 回傳。在熱門文章流程中，這會導致 `fetch_popular_article_results()` 將未出現在不完整 Feed 中的熱門路徑誤判為 Atom miss，進而觸發不必要的 Algolia fallback；在最新文章流程中，截斷的 Feed 也可能被誤當成最新的 5 篇文章。
2. 兩個函式拋出的 `FeedParseError` 例外訊息直接插入原始 `feed_url`，若 URL 含有 userinfo（帳密）或敏感 query parameters，會將機密資訊洩漏到錯誤訊息與日誌。

重現方式：以 `httpx.MockTransport` 回傳 `bozo=True`（如未閉合的 `<feed>`，但內含至少一筆 `<entry>`）的 HTTP `200` 回應，並使用含 userinfo 與 query secret 的 `feed_url`（例如 `https://user:secret@example.com/atom.xml?token=abc#frag`）呼叫 `fetch_articles_by_paths()` 或 `fetch_latest_articles()`；兩者皆不會拋出 `FeedParseError`（若所有 entry 都無效時才會拋出，且例外訊息包含 `user:secret` 與 `token=abc`）。

## Root Cause

- `src/github_profile/fetchers/atom.py` 中的 `_fetch_and_build_articles()` 與 `_fetch_articles_by_paths()` 重複實作 HTTP 抓取、`feedparser.parse()` 與錯誤判斷邏輯。
- 兩者皆在判斷 `FeedParseError` 時附加了「沒有任何 entry 才拋錯」的條件（`_fetch_and_build_articles()` 檢查 `has_parse_error and not entries`；`_fetch_articles_by_paths()` 檢查 `has_parse_error and not parsed.entries`）。此行為延續自既有決策 `fix-atom-feed-fetching` / `3. 先執行 _parse_entry 過濾再判定 FeedParseError`（2026-12-04），原本是為了對輕微 `bozo` 警告保留容錯，但無法區分「輕微警告」與「截斷／損毀的不完整 Feed」。
- 兩個函式直接將未經遮罩的 `feed_url` 嵌入 `FeedParseError` 字串，未重用 `src/github_profile/fetchers/popular.py` 既有的 `_sanitize_url_for_error()`。

## Proposed Solution

在 `src/github_profile/fetchers/atom.py` 抽出共用的私有函式 `_fetch_parsed_feed()`，統一兩個 Atom fetch 函式的抓取、解析、完整性檢查與錯誤 URL 遮罩流程：

1. **拒絕不完整 Feed（推翻 `fix-atom-feed-fetching` 決策 3）**：在 `feedparser.parse()` 後立即檢查 `has_parse_error = (parsed.bozo and not is_non_xml_content_type) or not parsed.get("version")`。只要為真，即使 `parsed.entries` 非空，也立即拋出 `FeedParseError`；保留現行明確處理的 `NonXMLContentType` 特例（`NonXMLContentType` 且具備 `version` 時仍放行）。
2. **遮罩錯誤 URL**：從 `src/github_profile/fetchers/popular.py` 匯入既有 `_sanitize_url_for_error()`，於 `FeedParseError` 訊息中只保留安全的 scheme、host（含 IPv6 括號）、port 與 path，省略 userinfo、query 與 fragment；無法安全解析時使用固定遮罩文字 `<redacted URL>`。
3. **共用流程**：讓 `_fetch_and_build_articles()` 與 `_fetch_articles_by_paths()` 都呼叫 `_fetch_parsed_feed()`，其後各自的 `_parse_entry()` 驗證、排序、去重、canonical path 配對與封面解析邏輯維持不變。
4. **同步有效規格**：同步更新 `fetch-latest-articles` 與 `fetch-popular-articles` 兩份有效規格，不修改已封存的變更文件。

## Success Criteria

- 針對 `fetch_latest_articles()` 與 `fetch_articles_by_paths()`，`pytest tests/test_atom_fetcher.py` 驗證：
  - `bozo=True`（非 `NonXMLContentType`）且 parser 回傳 entries 時仍拋出 `FeedParseError`。
  - 無 entries 的 parse error（含無 `version`）仍拋出 `FeedParseError`。
  - 含帳密與敏感 query/fragment 的 `feed_url` 不會出現在 `FeedParseError` 例外訊息中，且保留安全的 `scheme://host[:port]/path`。
  - 無法安全解析的 malformed `feed_url` 在例外訊息中使用固定遮罩文字 `<redacted URL>`。
  - 非錯誤 Feed（含合法空 Feed 與含個別無效 entry 的合法 Feed）與 `NonXMLContentType`（具備有效 `version`）特例仍正常通過。
- `pytest` 與 `ruff check` 全數通過。
- `docs/spectra/specs/fetch-latest-articles/spec.md` 與 `docs/spectra/specs/fetch-popular-articles/spec.md` 在 archive 後反映一致的完整 Feed 檢查與錯誤 URL 遮罩規範。

## Impact

- Affected specs: `fetch-latest-articles`, `fetch-popular-articles`
- Affected code:
  - Modified:
    - `src/github_profile/fetchers/atom.py`
    - `tests/test_atom_fetcher.py`
    - `docs/spectra/specs/fetch-latest-articles/spec.md`（於 archive 時套用 delta spec）
    - `docs/spectra/specs/fetch-popular-articles/spec.md`（於 archive 時套用 delta spec）
  - New: 無
  - Removed: 無
