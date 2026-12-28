## Context

熱門文章資料流程包含 Popular API 路徑 fetcher、熱門文章 coordinator、Atom metadata fetcher、最新文章 Atom fetcher 與 Algolia metadata fetcher。這些公開函式都接受 timeout。Coordinator、`fetch_articles_by_paths()` 與 `fetch_popular_articles()` 原本只檢查 timeout 是否大於 0；NaN 與正無限值可能通過。`search_algolia_records()` 已檢查正有限值，但 request 必須明確使用該參數。`fetch_latest_articles()` 也已補上有限值驗證。

## Goals / Non-Goals

**Goals:**

- 所有上述公開 timeout 入口拒絕非有限或非正值，且在 request 前驗證。
- Coordinator 與 Atom / Popular API fetcher 保留 `ValueError`；Algolia 保留 `AlgoliaConfigurationError`。
- 每個 Algolia request（含 retry）明確使用 `search_algolia_records()` 收到的有限正值。
- 有效有限 timeout 呼叫維持既有輸出、client 邊界與 retry 行為。

**Non-Goals:**

- 不改其他未列出的 HTTP 呼叫、timeout 預設值、回應解析、資料正規化或熱門文章排序。
- 不新增 Algolia `httpx.Client` 注入參數，不從 Atom client 複製 auth、headers、cookies 或 client defaults。

## Decisions

### Validate timeout as positive and finite before network I/O

保留原決策：熱門文章 coordinator 與 `fetch_articles_by_paths()` 在任何 HTTP request 前以有限且大於零條件驗證，無效值使用 `ValueError`。這修正了單獨 `timeout <= 0` 無法拒絕 NaN 與正無限值的問題。

### Pass the validated timeout to every Algolia request

保留原決策：`search_algolia_records()` 維持正有限值驗證與 `AlgoliaConfigurationError`；`_search_batch()` 每次 `client.post()` 明確傳入相同 timeout。Managed client 的 default 不取代 request 層的參數契約。

### Keep Algolia transport and Atom client injection separate

保留 `algolia-trust-boundary` 的既有決策：Algolia 建立自己的 HTTPX client，使用獨立 transport 注入測試傳輸層；coordinator 的 client 僅供 Atom 使用。此 change 不複製 auth、headers、cookies 或其他 client defaults。

### Extend finite timeout validation to latest and Popular API fetchers

**Supersedes**: enforce-finite-popular-fetch-timeouts / 不調整其他 HTTP 呼叫或 timeout 預設值。

同一公開 timeout 契約也適用 `fetch_latest_articles()` 與 `fetch_popular_articles()`，因此兩者也拒絕 NaN、正負無限、0 與負值，並保留各自的 `ValueError`。這只擴大 timeout 驗證，不改有效呼叫的輸出或其他 HTTP 行為。

歷史範圍限制：不調整其他 HTTP 呼叫或 timeout 預設值。

## Implementation Contract

- `fetch_articles_by_paths()`、`fetch_latest_articles()`、`fetch_popular_articles()` 與 `fetch_popular_article_results()` 對 NaN、正負無限值、0、負值在 request 前拋出 `ValueError`，包括呼叫端注入 HTTPX client 的路徑。
- `search_algolia_records()` 對相同無效值在 request 前拋出 `AlgoliaConfigurationError`；每次 Algolia POST，包括重試，都傳入呼叫者的有限正值 timeout。
- 有效有限 timeout 的返回資料、Atom / Algolia client 邊界與 Algolia retry 行為保持不變。
- 測試必須確認上述無效值、request 前失敗、Algolia 每次 attempt 的 timeout，以及 coordinator 對 Atom 與 Algolia 的原值 forwarding。
- 範圍限於上述五個公開函式、其對應測試與 `fetch-popular-articles` / `fetch-latest-articles` delta specs。

## Risks / Trade-offs

- [相容性] 傳入 NaN 或無限值的呼叫會更早收到 `ValueError` 或 `AlgoliaConfigurationError`，而不再嘗試 request；有限正值呼叫維持原結果。
- [測試可觀察性] HTTPX MockTransport 看不到 `client.post()` 的 timeout keyword；Algolia 測試須在 request 呼叫邊界捕捉該參數，再由 MockTransport 驗證 retry 流程。
