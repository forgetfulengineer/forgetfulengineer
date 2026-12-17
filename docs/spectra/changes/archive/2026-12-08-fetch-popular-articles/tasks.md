## 1. 資料模型實作與驗證

- [x] 1.1 新增 `src/github_profile/models/popular_article.py` 並修改 `src/github_profile/models/__init__.py` 匯出 `PopularArticle`，實現「Validate PopularArticle data model」（依設計決策「1. 新增獨立 `PopularArticle` Pydantic 模型」）：`PopularArticle` 僅包含 `path: str`（非空）與 `rank: int`（`>= 1`），不含 `pageviews` 與 `allTime`；驗證：`uv run pytest tests/test_popular_article_model.py` 確認合法輸入可建立實例且空 `path` 或 `rank < 1` 會拋出 `ValidationError`。
- [x] 1.2 新增 `tests/test_popular_article_model.py` 涵蓋 `PopularArticle` 正常建立、`path` 空字串與 `rank < 1` 驗證失敗及欄位集合不含 `pageviews`/`allTime`；驗證：執行 `uv run pytest tests/test_popular_article_model.py` 全數通過。

## 2. Popular API Fetcher 與 Path 正規化

- [x] 2.1 [after: 1.1] 新增 `src/github_profile/fetchers/popular.py` 並修改 `src/github_profile/fetchers/__init__.py` 匯出 `DEFAULT_POPULAR_API_URL`、`PopularApiError` 與 `fetch_popular_articles`，實現「Normalize and deduplicate article paths」與「Extract top monthly popular articles in original order」（依設計決策「3. Path 正規化與無效路徑／去重／連續排名規則」）：剝除 `?query` 與 `#fragment` 等參數、以 `unquote` 解碼、統一為保留原始大小寫的 `/<segments>/` 格式、拒絕完整 URL 與 `.`/`..` 路徑遍歷並記警告略過、依 `data.month` 原順序去重並賦予連續 `rank`（1..5），完全忽略 `data.allTime` 與 `pageviews`；驗證：於 3.1 單元測試驗證各類路徑正規化、無效路徑略過與連續排名行為。
- [x] 2.2 [after: 1.1] 在 `src/github_profile/fetchers/popular.py` 實現「Fetch Popular API over HTTP」（依設計決策「2. `fetch_popular_articles` 介面設計與錯誤傳遞策略」）：驗證 `limit > 0` 與 `timeout > 0`，支援可選 `httpx.Client` 注入與預設短生命週期管理，驗證 HTTP 200 JSON 結構與 `code == "SUCCESS"`，對非 200（安全讀取選填 `code`/`message`/`errors`）、無效 JSON、非預期結構或業務錯誤碼拋出 `PopularApiError`，並保留 `httpx.RequestError` 向上傳遞；驗證：於 3.1 單元測試以 `httpx.MockTransport` 驗證所有成功與錯誤分支。

## 3. 單元測試與品質檢查

- [x] 3.1 [after: 2.1, 2.2] 新增 `tests/test_popular_fetcher.py`，使用 `httpx.MockTransport`（不依賴真實網路）完整測試「Fetch Popular API over HTTP」、「Extract top monthly popular articles in original order」與「Normalize and deduplicate article paths」，涵蓋：HTTP 200 正常解析、注入 `client` 與預設短生命週期、原順序保留與前 5 篇截斷、從 1 開始連續 `rank`、Path 各種格式正規化與去重、空資料與無效 Path 處理、忽略 `allTime` 與排除 `pageviews`、非 200 錯誤（含缺漏選填欄位與非 JSON 回應）、`code != "SUCCESS"`、連線失敗、Timeout、無效 JSON 與非預期結構；驗證：`uv run pytest tests/test_popular_fetcher.py` 全數通過。
- [x] 3.2 [after: 1.2, 3.1] 執行全套測試與程式碼風格檢查，確認未影響既有 `fetch-latest-articles` 功能且符合專案規範；驗證：`uv run pytest`、`uv run ruff check .` 與 `uv run ruff format --check .` 皆以退出碼 0 通過。
