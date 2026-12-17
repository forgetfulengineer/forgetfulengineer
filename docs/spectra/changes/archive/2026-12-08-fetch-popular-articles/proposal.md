## Why

專案目前僅具備抓取最新文章（`fetch-latest-articles`）的能力，尚未整合網站當月熱門文章來源。透過實作 `fetch-popular-articles`，從部署於 Netlify Functions (v2) 的 Popular API（基於 Google Analytics Data API / GA4）取得當月熱門文章排行並正規化其文章路徑，才能作為後續 Algolia Metadata 補全與 Profile README 渲染的可靠資料基礎。

## What Changes

- 新增 `PopularArticle` Pydantic 資料模型，僅表達正規化後的文章 `path` 與從 `1` 開始的連續排名 `rank`（不含 `pageviews` 與 `allTime` 資料）。
- 新增 Popular API Fetcher（`fetch_popular_articles`），透過專案既有的 `httpx` 模式呼叫 `https://forgetfulengineer-ga-data.netlify.app/api/popular-posts`，驗證 HTTP 狀態與 `code == "SUCCESS"`，僅擷取 `data.month` 並保留 API 原始順序。
- 實作文章 `path` 正規化與去重邏輯：剝除 `?query` 與 `#fragment` 等參數、解碼 URL 編碼、統一前導與尾端斜線為 `/<segments>/` 格式並保留原始大小寫，略過無效與重複路徑後回傳最多 5 篇 `PopularArticle`。
- 補充 Pytest 單元測試（以 `httpx.MockTransport` 隔離真實網路），涵蓋正常解析、前 5 篇截斷、連續排名、Path 正規化與去重、忽略 `allTime`／`pageviews`、非 200 錯誤回應與連線／JSON 異常處理。

## Capabilities

### New Capabilities

- `fetch-popular-articles`: 從 Popular API 取得 `data.month` 熱門文章清單，完成回應驗證、錯誤處理、Path 正規化與去重，並依原始順序輸出前 5 篇 `PopularArticle`。

### Modified Capabilities

<!-- 無既有規格變更 -->

## Impact

- **`src/`**
  - 新增（預估）：`src/github_profile/models/popular_article.py`（`PopularArticle` 模型）
  - 新增（預估）：`src/github_profile/fetchers/popular.py`（`DEFAULT_POPULAR_API_URL`、`PopularApiError`、`fetch_popular_articles`）
  - 修改：`src/github_profile/models/__init__.py`（匯出 `PopularArticle`）
  - 修改：`src/github_profile/fetchers/__init__.py`（匯出 Popular Fetcher 公開符號）
- **`tests/`**
  - 新增（預估）：`tests/test_popular_article_model.py`（`PopularArticle` 模型驗證測試）
  - 新增（預估）：`tests/test_popular_fetcher.py`（Popular API Fetcher 單元測試）
- **外部系統與相容性風險**
  - 相依外部服務 `https://forgetfulengineer-ga-data.netlify.app/api/popular-posts` 之回應結構與 `code: "SUCCESS"` 契約；若上游無預警變更 JSON 結構，Fetcher 會明確拋出錯誤而非回傳空清單，避免下游誤判。
  - 本變更為全新獨立能力，對既有 `fetch-latest-articles` 與 `Article` 模型無破壞性影響，亦無資料遷移需求。
