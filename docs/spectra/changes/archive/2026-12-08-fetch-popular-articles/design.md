## Context

專案目前透過 `fetch-latest-articles`（位於 `src/github_profile/fetchers/atom.py` 與 `src/github_profile/models/article.py`）抓取 Atom Feed 並產出 `Article` 模型。接下來需要取得網站當月熱門文章排行，資料來源為部署於 Netlify Functions (v2)、基於 Google Analytics Data API (GA4) 的無伺服器 REST API（`https://forgetfulengineer-ga-data.netlify.app/api/popular-posts`）。該 API 僅回傳各文章 `path` 與 `pageviews`（分 `month` 與 `allTime`），缺少標題、封面與發布日期等完整資訊，後續將由獨立的 Algolia Metadata Enrichment 流程補全。

延續 `fetch-latest-articles` 決策「1. 導入 Runtime 依賴與模組分層結構」與「4. 可注入 `httpx.Client` 與明確錯誤傳遞策略」，本變更僅新增 Model 與 Fetcher，不新增外部依賴或抽象基底類別，並維持 `models`（無 I/O）與 `fetchers`（僅負責抓取、驗證與正規化）的職責邊界。

## Goals / Non-Goals

**Goals:**

- 以專案既有 `httpx` 模式呼叫 Popular API，處理 HTTP 狀態碼、JSON 解析、業務 `code == "SUCCESS"` 驗證與網路／逾時錯誤。
- 僅擷取 `data.month`，依 API 原始順序保留最多 5 篇有效不重複文章，賦予從 `1` 開始的連續 `rank`。
- 實作可重複使用於後續 Metadata 對應的文章 `path` 正規化：剝除 `?query` 與 `#fragment` 等參數、解碼 URL 編碼、統一前導與尾端斜線為 `/<segments>/` 並保留原始大小寫，略過空值與無效路徑。
- 定義精簡的 `PopularArticle` Pydantic 模型（僅含 `path` 與 `rank`），並提供不依賴真實網路的 Pytest 單元測試。

**Non-Goals:**

- 不處理 `data.allTime` 累積熱門文章，也不保留 `pageviews` 欄位於輸出模型。
- 不負責 Algolia Metadata 查詢補全、文章封面檢查、JSON 寫入（`data/articles/popular.json`）或 README 渲染。
- 不建立 `BaseFetcher` 抽象基底類別或共用 HTTP Client 包裝框架。
- 不修改既有 `fetch-latest-articles`（`atom.py`）或 `Article` 模型。

## Decisions

### 1. 新增獨立 `PopularArticle` Pydantic 模型

- **選擇**：於 `src/github_profile/models/popular_article.py` 定義 `PopularArticle(BaseModel)`，僅包含 `path: str = Field(min_length=1)` 與 `rank: int = Field(ge=1)`，並於 `src/github_profile/models/__init__.py` 匯出。
- **理由**：既有 `Article` 模型強制要求 `title`、`url`、`cover`、`published`，Popular API 不提供這些欄位；建立獨立精簡模型可維持型別安全與 Pydantic 驗證一致性，且不會污染 `Article` 結構。
- **替代方案**：暫用 `dict[str, str | int]` 或 `dataclass`（已拒絕：前者缺乏執行期驗證與模型一致性，後者與專案 `models/` 採 Pydantic 的慣例不同）。

### 2. `fetch_popular_articles` 介面設計與錯誤傳遞策略

- **選擇**：於 `src/github_profile/fetchers/popular.py` 實作 `fetch_popular_articles(api_url: str = DEFAULT_POPULAR_API_URL, *, client: httpx.Client | None = None, limit: int = 5, timeout: float = 10.0) -> list[PopularArticle]` 與自訂例外 `PopularApiError(ValueError)`，並於 `src/github_profile/fetchers/__init__.py` 匯出。
- **理由**：對齊 `fetch_latest_articles` 的可注入 `httpx.Client` 設計，未傳入 `client` 時於 `with httpx.Client(timeout=timeout)` 建立短生命週期連線，便於測試 `MockTransport` 與未來 Pipeline 共用連線。當發生非 HTTP 200（嘗試安全解析 JSON 錯誤 `code` 與 `message`，不假設選填欄位必存在）、無效 JSON、非預期結構或 `code != "SUCCESS"` 時拋出 `PopularApiError`；`httpx.RequestError`（含連線失敗與 Timeout）直接向上拋出，確保下游不會誤將失敗當成空清單。
- **替代方案**：網路或 API 失敗時回傳空列表 `[]`（已拒絕：會導致下游 Storage 誤覆蓋既有資料）。

### 3. Path 正規化與無效路徑／去重／連續排名規則

- **選擇**：實作 `normalize_popular_path`（或模組內共用正規化函式）：
  1. 檢查輸入為 `str` 且 `strip()` 後非空；拒絕含 `scheme`、`netloc` 或 `//` 開頭的完整 URL／協定相對路徑。
  2. 以 `urllib.parse.urlparse` 剝除 `?query` 與 `#fragment` 等參數後取 `path`。
  3. 以 `urllib.parse.unquote` 解碼 percent-encoding，依 `/` 分段並過濾空段；若無任何有效段（如 `"/"`）或包含 `"."`／`".."` 路徑遍歷段則判定無效。
  4. 組合為 `f"/{'/'.join(segments)}/"`，完整保留原始大小寫與路徑結構。
  單筆缺乏 `path` 或正規化失敗時以 `logger.warning` 記錄並略過；依 API 原始順序以正規化後 `path` 去重，通過者依序賦予連續 `rank`（`1..N`，上限 `limit=5`）。
- **理由**：實測 Popular API 回傳路徑皆為 `/<segments>/` 且區分大小寫；剝除 `?query`/`#fragment` 等參數並統一斜線與 URL 編碼可避免同一篇文章被拆成多筆，連續排名則確保在略過無效或重複項目後仍能提供完整且無跳號的 Top 5 清單。
- **替代方案**：保留原始陣列索引作為 `rank` 或直接拒絕含 `?query` 路徑（已拒絕：前者會產生斷號排名，後者會無故丟棄帶追蹤參數的有效熱門文章）。

## Implementation Contract

- **In Scope**:
  - `PopularArticle` 模型驗證：`path` 需為非空正規化字串、`rank` 為 `>= 1` 的整數，模型不包含 `pageviews` 與 `allTime`。
  - `fetch_popular_articles` 參數驗證（`limit <= 0` 或 `timeout <= 0` 拋出 `ValueError`）、可選 `httpx.Client` 注入與預設短生命週期管理。
  - HTTP 200 回應解析：檢查回應為 JSON object、`code == "SUCCESS"`、`data` 為 object 且 `data.month` 為 list；不符合時拋出 `PopularApiError`。
  - 非 HTTP 200 回應處理：解析選填的 `code` / `message` / `errors` 欄位（容忍缺少欄位或非 JSON 回應）並拋出 `PopularApiError`；連線失敗與 Timeout 保留 `httpx.RequestError` 傳遞。
  - `data.month` 擷取與轉換：不重新排序、不讀取 `data.allTime`、不輸出 `pageviews`、正規化 `path`（剝除 query/fragment、unquote、統一前後斜線、保留大小寫、拒絕完整 URL 與路徑遍歷）、記警告並略過無效筆數、依正規化 `path` 去重、賦予連續 `rank`（1..5）。
  - Pytest 單元測試（使用 `httpx.MockTransport`）與 `ruff check` / `ruff format --check` 通過。
- **Out of Scope**:
  - Algolia Metadata 補全、封面 URL 驗證、`data/articles/popular.json` 寫入、README 模板渲染與 CLI/Pipeline 整合。

## Risks / Trade-offs

- [Upstream Popular API 無預警調整 JSON schema 或錯誤格式] → Fetcher 對非預期型別與缺少必要鍵值顯式拋出 `PopularApiError`，對選填錯誤欄位採防禦性 `.get()` 讀取，避免 `KeyError` 或靜默回傳空資料。
- [URL 編碼後出現空白或特殊字元] → `unquote` 後若整段為空或含 `.` / `..` 仍會被判為無效並記錄警告略過，不影響其餘有效文章。

## Migration Plan

本變更僅新增獨立模組與測試，不涉及既有資料格式異動或遷移作業。

## Open Questions

無；所有邊界條件（連續排名、剝除 `?query`/`#fragment`、`LANGUAGE.md` 更新）已於設計討論確認。
