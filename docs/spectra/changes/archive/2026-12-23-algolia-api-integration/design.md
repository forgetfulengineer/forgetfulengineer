## Context

Repository 目前有 HTTPX、Pydantic、Feedparser、Atom fetcher、Popular API fetcher 與 Article model。Article.published 是 UTC date。Popular fetcher 回傳月熱門 Path / rank；Atom fetcher 的公開入口回傳最新文章，不足以判斷任意熱門 Path 是否存在於完整 Feed。Repository 尚無 Algolia fetcher 或熱門 Metadata coordinator；也尚無 JSON storage、README generator、pipeline 或 profile update workflow。

根目錄 .env 已由 .gitignore 排除。應用程式不依賴該檔案路徑，唯一 API key source 是 process environment variable ALGOLIA_SEARCH_API_KEY。開發者可使用 uv run --env-file .env 注入本機值；任何部署環境，包括未來 GitHub Actions，只要將 secret / credential 注入同名 process environment variable，即可使用相同程式碼。本 change 不建立或修改 GitHub workflow。

## Goals / Non-Goals

**Goals:**

- 掃描完整 Atom Feed 以判斷熱門 Path 是否已有 Atom Metadata；只對缺少項目查 Algolia。
- 精確驗證 slug 和 permalink Path，並建立通過既有 Article validation 的 metadata。
- 回傳含 path、rank、Article optional value 與 metadata_source 的熱門 resolution result；讓下游能辨識 unresolved。
- 遵循 Article.published UTC date 契約；以環境變數讀取 API key；使用有限重試與可測試的 HTTPX client。

**Non-Goals:**

- JSON storage、README generator、profile pipeline、profile update workflow、Git commit 或任何發布行為。
- 保證 unresolved 時既有 README 區塊保持不變；此行為屬於未來 storage / generator 呼叫端的發布責任。
- 修改 Algolia Index 設定或加入 Algolia SDK / dotenv 依賴。
- 修改 Article 欄位、Atom 最新文章回傳契約或 Popular API 排名契約。

## Decisions

### 以 Atom 完整 Feed Metadata 優先並新增熱門文章協調器

新增針對熱門 Path 查找 Atom Metadata 的能力，必須掃描完整 Feed，但僅對匹配的熱門 entries 建立 Article / resolve cover。熱門整合器依 Popular rank 保序：Feed 命中使用 Atom；未命中項目才送 Algolia。既有 fetch_latest_articles 與 fetch_popular_articles 的公開輸出保持不變。

不以最新文章清單或提高 limit 的方式判斷完整 Feed 是否命中，因為前者只有最新 5 篇，後者仍無法保證涵蓋 Feed 全文。

### 使用 Multi-Queries 搜尋 slug 並以 slug 與 Path 驗證 identity

每篇 Atom 未命中文章各有一個 operation，request POST 到 Algolia Multi-Queries endpoint；每批最多 50 operations，每個 operation 在同一層指定 indexName、query slug、hitsPerPage、restrictSearchableAttributes 與 attributesToRetrieve；不得把搜尋參數包在 params 物件內。搜尋欄位只限 slug，retrieve 欄位限定為 Metadata 轉換所需欄位。依 response results 順序映回輸入 Path。

接受 hit 的必要條件是 slug exact match，且 permalink 正規化 Path 與 Popular Path 保留大小寫後完全相同；恰有一筆符合才接受。零筆 unresolved，多筆視為資料異常。不可直接取第一筆 hit。

### API key 從 process environment 讀取

Fetcher 讀取 ALGOLIA_SEARCH_API_KEY，缺少或空白時在 request 前回報 configuration error。Fetch code 不解析 .env、不讀取特定本機檔案、不設 fallback key，也不記錄 key 或 headers。本機由 uv run --env-file .env 提供環境變數；未來任何 GitHub Actions job 以 secrets.ALGOLIA_SEARCH_API_KEY 指派相同 env 名稱即可相容，而不需要程式碼改讀 GitHub 專用設定。

替代方案是加入 python-dotenv 或把 .env path 寫進應用程式；不採用，因 uv 已支援本機 dotenv 載入，雲端部署本來就以 process environment 傳入 secrets。

### Article 日期、cover 與欄位沿用現有契約

Algolia Unix 秒級 date 以 UTC 轉為 date，放入既有 Article.published；不新增 timestamp。Title 使用 html.unescape；categories / tags 缺值使用空陣列。Cover 僅使用 Algolia record 的 cover，支援相對與絕對 HTTP URL，不由 slug 推導檔名。Article schema validation 失敗時該 hit 不接受。

### 將 unresolved 保留為明確結果而不假裝完整 Article

整合器對每個 PopularArticle 保留 path 和 rank；resolved 項目有完整 Article 並標記 atom / algolia，unresolved 項目 article 為 None 並標記 fallback。單篇 unresolved 不阻止其他項目解析。呼叫端可根據 unresolved 狀態決定是否更新資料。

這個 fetcher 不會直接丟棄 unresolved Path，也不決定 README / JSON 的發布策略。要確保 README 熱門區塊沿用既有內容，未來呼叫端必須在不完整結果時沿用有效舊熱門資料；那項行為不屬於本 change。

### 沿用 HTTPX 與 Pydantic，不增加整合依賴

使用注入式 httpx.Client 和 MockTransport 做 REST 呼叫與測試；3 次總嘗試的有限重試只涵蓋 connection / timeout、429、5xx，429 遵循有效 Retry-After。401 / 403、invalid JSON、overall response schema error 和重試耗盡向呼叫端拋出 integration error；單筆 hit mismatch / schema invalid 只標記該筆 unresolved。

## Implementation Contract

- 公開整合 fetcher 接收 PopularArticle 清單、Feed / API endpoint 設定及 optional httpx.Client，回傳相同順序、相同 rank 的熱門 resolution results。
- Atom lookup 使用完整 Feed；Atom 命中的 Path 不得出現在 Algolia requests。Algolia 空 query list 不發 request；非空 operations 每批 1–50 筆，response results 與輸入 Path 一一對應。
- Algolia Search key 唯一來源是 os.environ["ALGOLIA_SEARCH_API_KEY"]；未設定 / 空白時發出明確設定錯誤，且在網路 request 前失敗。每筆 Multi-Queries request 將 query parameters 放在 operation 頂層，符合 Algolia Search REST API shape。dotenv 載入由執行器負責，不在 fetcher 內。
- 只有 slug 與 permalink normalized Path 同時 exact match 且恰一筆的 hit 可產生 Article。Article.published 為 UTC date；cover 使用 record 原值正規化；pageviews、objectID、descriptionStrip 不加入 Article。
- Hit 無符合項、重複符合或單筆欄位無效時保留 path/rank，Article=None，metadata_source=fallback；其餘單筆仍正常回傳。批次 transport / top-level response schema failure 以 exception 回報，不偽裝成文章不存在。
- In scope: Atom / Popular / Algolia fetcher、resolution model、相關 exports 和 tests。Out of scope: storage、JSON、README、pipeline、workflow、Git 操作、Algolia Index 設定與 secret 建立。
- 測試以 MockTransport / model validation 斷言 request headers / shape、env key source、分批對應、case-sensitive Path、UTC date、相對 / 絕對 cover、retry / error classification 和 unresolved isolation。

## Risks / Trade-offs

- 整份 Feed 要完整掃描 → 只對熱門 Path 建立 Article 與檢查 cover，避免對所有 Feed entries 做 cover HTTP checks。
- Algolia fuzzy results 可能含近似 hit → slug 與 permalink Path 雙重精確比對。
- unresolved 仍回傳給下游 → 本 change 不會自行保護 README；後續發布流程必須以 unresolved 作完整性判斷。
- 部署環境沒注入同名 env → request 前清楚失敗，不會退回本機 .env 或硬編碼 key。

