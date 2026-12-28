## Context

熱門文章整合器先用呼叫端提供的 HTTPX client 查 Atom，Atom 未命中時再呼叫 Algolia。HTTPX client 的 auth 與預設 headers 屬於 client 範圍，因此把同一 client 用於不同 host 會擴大敏感設定的傳送邊界。Algolia permalink 現行 identity 檢查只看 path，不能保證 Article.url 指向本站。

既有決策「algolia-api-integration / 使用 Multi-Queries 搜尋 slug 並以 slug 與 Path 驗證 identity」保留 slug 與大小寫敏感 path exact-match，以及唯一命中規則。本 change 在這些條件外增加 HTTPS origin 驗證。既有「algolia-api-integration / API key 從 process environment 讀取」亦保留，Algolia key 仍由 process environment 取得。

## Goals / Non-Goals

**Goals:**
- Atom 繼續使用呼叫端注入的 HTTPX client，行為與解析順序不變。
- Algolia request 不使用呼叫端 client 的 auth 或預設 headers。
- 測試仍可替換 Algolia HTTP transport。
- 僅接受 HTTPS、host 與 port 均符合 SITE_BASE_URL、沒有 userinfo 的 permalink，再進行現有 slug/path/唯一命中驗證。
- malformed permalink 與 origin 不符的 hit 保持 unresolved。

**Non-Goals:**
- 不改熱門文章順序、rank、Atom 優先順序或 fallback 語義。
- 不調整 Algolia operation、index、API key 來源、retry 與 response error 語義。
- 不更改 Article schema、cover URL 政策或其他外部資料來源的驗證。

## Decisions

### Algolia transport 與 Atom client 分開注入

熱門文章協調器保留原本的 `client` 參數並只傳給 Atom。Algolia 搜尋使用獨立建立的 HTTPX client；提供獨立的 transport 注入點供測試替換傳輸層，不從呼叫端 client 讀取或複製 auth、headers、cookies 或其他 client defaults。這避免依賴 HTTPX 私有欄位來取出 transport，也避免複製敏感預設值。

替代方案是沿用呼叫端 client 並在 request 上覆寫 auth 或清除 headers；這不足以可靠清除未知的 client 預設 headers。直接讀取 client 私有 transport 可保留舊測試介面，但耦合 HTTPX 私有實作，因此不採用。

### 驗證 permalink 完整 origin 後再比對 path

解析 permalink 時使用標準 URL parsing，要求 scheme 為 HTTPS、hostname 與 SITE_BASE_URL 相同、有效 port 與 SITE_BASE_URL 相同，且 username/password 均不存在。再用既有正規化及大小寫敏感 path exact-match 規則驗證。任何 malformed URL、userinfo、其他 scheme/host/port 都視為該 hit 不匹配；零筆符合仍 unresolved，多筆符合仍按既有規則視為 anomaly。

替代方案是只比對 hostname 或只比對 path；它們分別會放過非標準 port 或外站同 path，不符合預期 origin 邊界。

## Implementation Contract

- 呼叫端的 `httpx.Client` 仍只供 Atom fetcher 使用；其 Basic/Bearer auth 與預設 headers 不會出現在 Algolia request。
- Algolia fetcher 可接受獨立 HTTPX transport 供測試使用；未注入時建立有既有 timeout 的短期 client。不得透過呼叫端 client 的私有屬性取得 transport。
- permalink origin 的比較以 `SITE_BASE_URL` 為基準，等價 origin 須為 HTTPS、相同 hostname 與 port，且無 userinfo；HTTPS 預設 port 與明確的 443 視為相同有效 port。
- 只有同時滿足 origin、slug、正規化 path 與唯一命中條件的 hit 才建立 Article；malformed、origin 不符或非唯一命中皆不建立 Article，並沿用既有 fallback 結果。
- 驗證以 `tests/test_algolia_fetcher.py` 和 `tests/test_popular_articles.py` 的回歸測試確認 transport/auth 邊界、各 origin 邊界，以及 Atom client 與流程不變。

**範圍內：** `popular_articles.py`、`algolia.py` 及兩個對應測試檔的 Algolia client/transport 邊界與 permalink 驗證。

**範圍外：** Atom HTTP 行為、Popular API、排序/rank、fallback 形狀、Algolia 查詢/retry 與 Article 欄位轉換。

## Risks / Trade-offs

- **獨立 transport 注入點會調整 Algolia 測試呼叫方式** → 只改 Algolia transport 測試入口；Atom 既有 client 注入保留，並以整合測試確認兩條 request 路徑彼此隔離。
- **URL parser 對無效 port 或格式輸入可能拋出例外** → 將 parser 及 port 存取錯誤歸類為不匹配，避免 malformed permalink 逸出為 exception。


