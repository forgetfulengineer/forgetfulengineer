## 1. Atom Feed 完整性檢查與錯誤 URL 遮罩實作

- [x] 1.1 修改 `src/github_profile/fetchers/atom.py`：依 `design.md` 的「1. 抽出 `_fetch_parsed_feed()` 共用並嚴格拒絕不完整 Feed」與「2. 重用 `_sanitize_url_for_error()` 遮罩 `FeedParseError` 中的 `feed_url`」實作共用私有函式 `_fetch_parsed_feed(feed_url, *, client)`，重用 `github_profile.fetchers.popular._sanitize_url_for_error()` 並讓 `_fetch_and_build_articles()` 與 `_fetch_articles_by_paths()` 共用；對應 `Fetch Atom feed over HTTP` 與 `Enrich monthly popular articles from Atom before Algolia`，使非 `NonXMLContentType` 的 `bozo=True` 或缺少 `version` 時即使 `parsed.entries` 非空也立即拋出遮罩後 URL 的 `FeedParseError`（保留 `NonXMLContentType` 且具備 `version` 的特例，且不更動 `_parse_entry()`、`popular_articles.py` 與 `popular.py`）。驗證方式：`uv run pytest tests/test_atom_fetcher.py tests/test_popular_articles.py` 執行無語法或型別錯誤，並檢視 `_fetch_parsed_feed()` 已取代兩處重複的抓取與解析判斷。

## 2. 單元測試補齊

- [x] 2.1 [after: 1.1] 修改 `tests/test_atom_fetcher.py`：為 `fetch_latest_articles()` 與 `fetch_articles_by_paths()` 新增測試，驗證非 `NonXMLContentType` 的 `bozo=True`（含 parser 回傳 entries）以及缺少 `version`（無 entries 或有 entries）的回應皆拋出 `FeedParseError`、非錯誤 Feed（含合法空 Feed 與含個別無效 entry 的合法 Feed）與 `NonXMLContentType`（具備有效 `version`）特例維持正常通過，對應 `Fetch Atom feed over HTTP` 與 `Enrich monthly popular articles from Atom before Algolia`。驗證方式：`uv run pytest tests/test_atom_fetcher.py -k "bozo or versionless or non_xml_content_type or empty_feed"` 全數通過。
- [x] 2.2 [after: 2.1] 修改 `tests/test_atom_fetcher.py`：為 `fetch_latest_articles()` 與 `fetch_articles_by_paths()` 新增錯誤 URL 遮罩測試，驗證 credential-bearing 與帶敏感 query/fragment 的 URL（如 `https://user:secret@example.com:8443/atom.xml?token=abc#frag`）在 `FeedParseError` 訊息中僅保留 `https://example.com:8443/atom.xml` 且不包含 `user`、`secret`、`token=abc`、`frag`，以及無法安全解析的 malformed URL（如 `https://user:secret@example.com:bad/atom.xml?token=abc`）顯示 `<redacted URL>` 且不洩漏原始 URL。驗證方式：`uv run pytest tests/test_atom_fetcher.py -k "redact"` 全數通過。

## 3. 整合驗證

- [x] 3.1 [after: 2.2] 執行完整測試套件與靜態檢查，確認 `fetch_latest_articles()`、`fetch_articles_by_paths()`、`fetch_popular_article_results()` 與既有 `popular` / `algolia` 流程無迴歸錯誤且符合程式碼風格規範；對應 `Fetch Atom feed over HTTP` 與 `Enrich monthly popular articles from Atom before Algolia`。驗證方式：`uv run pytest` 與 `uv run ruff check` 皆以 exit code 0 通過。

