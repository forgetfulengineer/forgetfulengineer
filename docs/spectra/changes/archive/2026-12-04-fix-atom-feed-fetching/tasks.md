## 1. 修正 Atom Feed HTTP 擷取與 XML 解析

- [x] 1.1 修改 `src/github_profile/fetchers/atom.py`（修改）中的 `_fetch_and_build_articles`，落實 Fetch Atom feed over HTTP 的 HTTP 轉址與基底 URI 解析：在 `client.get` 呼叫點明確傳入 `follow_redirects=True`，並改以 `response.content` 傳入 `feedparser.parse` 同時附帶正規化 `response_headers`（保留 `content-type` 並以 `urljoin` 或 `str(response.url)` 設定絕對 `content-location`）；驗證方式：透過 `uv run pytest tests/test_atom_fetcher.py` 確認 `3xx` 轉址跟隨、非 `<` 開頭文本不觸發外部讀取、非 UTF-8 XML 宣告編碼解碼與相對 `<link>` 展開皆通過。
- [x] 1.2 [after: 1.1] 修改 `src/github_profile/fetchers/atom.py`（修改）中的 `_fetch_and_build_articles`，將 `FeedParseError` 檢查移至 `_parse_entry` 迴圈之後並依 `(parsed.bozo or not parsed.get("version")) and not entries` 判定失敗（先執行 `_parse_entry` 過濾再判定 `FeedParseError`）；驗證方式：透過 `uv run pytest tests/test_atom_fetcher.py` 確認 `bozo` 或缺少 `version` 且僅含無效殘缺 entry 時拋出 `FeedParseError`，而合法空 Feed 仍回傳 `[]`。

## 2. 補齊回歸測試與品質檢查

- [x] 2.1 [after: 1.2] 修改 `tests/test_atom_fetcher.py`（修改），新增覆蓋 Fetch Atom feed over HTTP 新場景的單元測試（`301`/`302` 轉址跟隨、非 `<` 開頭純文字回應、無 HTTP charset 之 `iso-8859-1` XML 宣告位元組、缺乏 `xml:base` 之相對 `<link>`、含殘缺 entry 之 `bozo`／無 `version` payload 拋出 `FeedParseError`、合法空 Atom Feed 回傳 `[]`）；驗證方式：執行 `uv run pytest tests/test_atom_fetcher.py` 全數通過。
- [x] 2.2 [after: 2.1] 執行全套測試與 Lint／格式檢查，確認變更未破壞既有功能與程式碼規範；驗證方式：執行 `uv run pytest`、`uv run ruff check .` 與 `uv run ruff format --check .` 皆以 exit code 0 通過。
