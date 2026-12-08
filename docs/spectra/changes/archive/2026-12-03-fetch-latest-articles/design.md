## Context

專案已完成 `project-foundation`（Python 3.14+、`uv`、`ruff`、`pytest` 與基礎 CI）以及 `fetch-latest-articles` 初版實作。配合下游 Profile README 產生流程，需讓 `Article` 模型包含經存在性驗證的主圖 `cover`，並將 `published` 收斂為僅保留日期（UTC `date`）。

實測目標 Atom Feed（Hexo 產出）之 `<entry>` 結構包含 `title`、`link[href]`、`published`、`updated`、`summary`、`author` 及多個 `<category term="..." scheme="..."/>`，其中 `scheme` 明確以 `/categories/...` 與 `/tags/...` 區分分類與標籤；文章主圖規則為 `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp`，不存在時 fallback 至 `https://forgetfulengineer.github.io/img/og_image.png`。

## Goals / Non-Goals

**Goals:**
- 在 `pyproject.toml` 納入 `httpx`、`feedparser`、`pydantic` Runtime 依賴並同步 `uv.lock`。
- 建立與調整 `Article` Pydantic 模型，統一文章欄位型別（`title`、`url`、`cover`、`published` 為 UTC `date`、選填 `categories`/`tags`）。
- 建立 Atom Feed Fetcher，支援可選注入 `httpx.Client`、依 `scheme` 區分 `categories`/`tags`、排除無效 Entry、內部以 UTC `datetime` 降冪排序去重後取最新 5 篇，並對該 5 篇進行 `cover` 存在性驗證（最多 3 次）與 fallback。
- 建立完整 Pytest 單元測試與 Atom XML Fixture，以 Mock 隔離外部網路。

**Non-Goals:**
- 不實作 JSON 寫入、原子檔案替換、README Jinja2 渲染或 GitHub Actions 排程（留待 Storage / Generator / Pipeline 變更處理）。
- 不實作 Popular Articles API Fetcher。
- 不建立 `BaseFetcher` 抽象基底類別或過度的 HTTP Client 包裝層。
- 不在本階段引入獨立靜態型別檢查器（沿用 `project-foundation` 之 `3. 型別檢查策略`，以 Ruff `UP` 與 Python 3.14+ 原生型別標註維持品質）。

## Decisions

### 1. 導入 Runtime 依賴與模組分層結構
- **選擇**：於 `pyproject.toml` 加入 `httpx`、`feedparser`、`pydantic`，並建立 `src/github_profile/models/article.py`（`Article` 模型）與 `src/github_profile/fetchers/atom.py`（Atom Fetcher）。
- **理由**：承接 `project-foundation` 留待業務功能提案時納入依賴之規劃，並遵循 `models`（無 I/O）與 `fetchers`（僅抓資料與轉換，無儲存/呈現）之職責分離。
- **替代方案**：將所有邏輯放入單一模組或預先建立 `BaseFetcher` 抽象類別（已拒絕，前者混雜職責，後者違反 YAGNI）。

### 2. 精簡 `Article` 模型與 UTC `date` 日期正規化
- **選擇**：`Article` 定義必要欄位 `title: str`、`url: HttpUrl`、`cover: HttpUrl`、`published: date`（UTC 日期），以及選填欄位 `categories: list[str] = []`、`tags: list[str] = []`；不包含 `updated`、`summary`、`author`。模型驗證器於收到 `datetime` 或含時區 ISO 字串時先換算為 UTC 再取 `.date()`，避免跨時區午夜前後日期錯位；Fetcher 內部先以完整 UTC naive `datetime` 排序與去重後，再將 `published` 轉為 `date` 建構 `Article`。
- **理由**：保留頁面呈現所需的精簡 `YYYY-MM-DD` 日期格式，同時在 Fetcher 內部維持同日多篇文章的排序穩定性。
- **替代方案**：直接在 `Article` 存字串或直接截取前 10 字元（已拒絕，會失去型別檢查且在跨時區時造成日期誤差）。

### 3. 依 `category.scheme` 路徑分類並忽略未預期值
- **選擇**：解析每個 `category` 元素的 `scheme` 屬性（透過 `urllib.parse.urlparse(scheme).path`）：路徑含 `/categories/` 歸入 `categories`，含 `/tags/` 歸入 `tags`，並各自維持首次出現順序去重；若 `scheme` 缺失或不符合上述兩者，直接忽略該筆 `category`。
- **理由**：不依 `term` 文字猜測，完全以 Feed 結構化 `scheme` 為準，且避免未預期分類污染 `categories` 或 `tags`。
- **替代方案**：新增 `extra_categories` 欄位保留未預期 `scheme` 或全數歸入 `tags`（已拒絕，前者增加模型複雜度，後者導致錯誤歸類）。

### 4. 可注入 `httpx.Client` 與明確錯誤傳遞策略
- **選擇**：Fetcher 函式（`fetch_latest_articles`）接受可選 `httpx.Client`；未傳入時內部建立短生命週期 `httpx.Client(timeout=timeout)` 並於 `with` 區塊關閉。Feed 本身的 HTTP 狀態錯誤、Timeout／網路傳輸例外及 `feedparser` 無法解析之無效 Feed 一律拋出明確例外；單筆 Entry 缺少必要欄位或 `published` 無效時則記錄警告並排除該筆。
- **理由**：注入 `client` 可直接支援測試 MockTransport 與未來 Pipeline 共用連線；Feed 層級失敗拋出例外可確保下游 Storage 不會誤將失敗當成空列表而覆蓋既有資料。
- **替代方案**：網路失敗回傳空列表 `[]`（已拒絕，會導致下游誤判為無文章並破壞資料完整性）。

### 5. 排序後驗證文章封面與有限重試 Fallback
- **選擇**：於排序、去重並截斷為最多 5 篇之後，才對這 5 篇文章逐一解析與驗證 `cover`：從 `url` 路徑最後一段（去除尾端 `/`）取得 `<slug>` 組成 `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp`，透過同一個 `httpx.Client` 先發送 `HEAD`（`follow_redirects=True`），若回 `405` 則改以串流 `GET` 檢查。遇到 `404` / `410` 或空 `slug` 不重試並直接 fallback；遇到 Timeout、傳輸錯誤、`5xx` 或 `429` 最多嘗試 3 次，3 次皆失敗時 fallback 至 `https://forgetfulengineer.github.io/img/og_image.png`。
- **理由**：只檢查最終選出的 5 篇可避免對大量歷史文章發無謂請求；將 I/O 檢查留在 Fetcher 而非 `Article` 模型內，維持 `models` 層無 I/O 原則。
- **替代方案**：於 `Article` validator 內發請求或對所有 Entry 先檢查封面（已拒絕，前者違反分層原則，後者浪費網路請求）。

## Implementation Contract

- **In Scope**：
  - `pyproject.toml` 與 `uv.lock` 新增 `httpx`、`feedparser`、`pydantic`。
  - `Article` Pydantic 模型（`title`、`url`、`cover`、`published: date`、`categories`、`tags`）與 `published` UTC `date` 驗證器。
  - Atom Feed Fetcher 函式：HTTP GET、XML 解析、scheme 分類、Entry 驗證與排除、依 `url` 去重、依完整 UTC `datetime` 降冪排序並取最多 5 篇，最後對前 5 篇驗證 `cover`（最多 3 次，失敗 fallback `og_image.png`）。
  - 涵蓋所有規格情境之 Pytest 單元測試與本地 Atom XML Fixture（無真實網路依賴）。
- **Out of Scope**：
  - JSON 讀寫（`data/articles/latest.json`）、README 模板渲染、Git 操作與 CI/CD 排程變更。
- **可觀察介面與資料形狀**：
  - `Article` 驗證失敗時拋出 `pydantic.ValidationError`；`published` 為 `datetime.date`（UTC 日期），`cover` 為必填 `HttpUrl`。
  - Fetcher 成功時回傳 `list[Article]`（長度 `0..5`，依原始發布時間由新到舊排序，無重複 `url`）。
- **錯誤與失敗模式**：
  - Feed 本身的 HTTP 4xx/5xx、Timeout、連線錯誤、無效 XML（`bozo` 且無有效內容）拋出明確例外（`httpx.HTTPError` 或 `FeedParseError`）。
  - 單筆 Entry 缺少 `title`、`link.href`、`published` 或 `published` 無法解析時排除該筆，不以 `updated` 或目前時間補值。
  - 單篇封面檢查失敗（`404`/`410` 或暫時性錯誤重試 3 次皆失敗）一律降級為 `https://forgetfulengineer.github.io/img/og_image.png`，不中斷文章回傳。
- **驗收標準**：
  - `uv sync --locked`、`uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 與 `spectra coverage fetch-latest-articles --json` 全部通過（Exit Code 0），且單元測試全數透過 Mock 執行不觸發真實網路請求。

## Risks / Trade-offs

- [新增 Runtime 依賴於 Python 3.14+ 環境可能出現相容性問題] → 透過 `uv lock` 鎖定與執行 `uv run pytest` 及 CI 驗證相容性。
- [封面圖片檢查增加最多 5 × 3 次 HTTP 請求] → 僅針對排序截斷後的前 5 篇執行，且對 `404`/`410` 不重試、優先使用 `HEAD` 減少傳輸量。
- [外部 Feed 暫時性錯誤導致流程中斷] → 明確拋出例外讓呼叫端（Pipeline / GitHub Actions）中止該次更新，保護既有資料不被覆蓋。

## Migration Plan

- 本次無既有資料遷移需求。
- 開發環境執行 `uv sync` 安裝新增之 Runtime 依賴即可。
- 若需回滾，還原 `pyproject.toml`、`uv.lock` 與對應模組／測試即可。

## Open Questions

- 無（`cover` 驗證規則、3 次重試與 `published` 僅保留 UTC 日期已確認）。
