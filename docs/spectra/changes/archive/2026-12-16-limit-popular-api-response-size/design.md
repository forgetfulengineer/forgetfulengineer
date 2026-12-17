## Context

Popular API fetcher 需要限制 HTTP 回應本文，成功與非 200 回應都須在解析 JSON 前受限。初版改為 `iter_bytes()` 後雖能限制累積本文，仍不能嚴格限制解壓峰值：目前 HTTPX `Response.iter_bytes()` 先呼叫 content decoder，再以 `chunk_size` 切分解碼結果。小型 gzip 本文因此可能在 fetcher 檢查累積大小前生成巨大的暫存 bytes。HTTPX 提供不套用 Content-Encoding 解碼的 `iter_raw()`，可避免這段隱式解壓（HTTPX QuickStart: https://www.python-httpx.org/quickstart/）。

## Goals / Non-Goals

**Goals:**

- Popular API 本文上限為 1 MiB（1,048,576 bytes），包含有效 `Content-Length` 預檢與實際本文讀取量。
- 請求要求 `Accept-Encoding: identity`；回應若宣告非 `identity` 的 `Content-Encoding`，在讀本文前以 `PopularApiError` 拒絕。
- 以 `iter_raw(chunk_size=64 * 1024)` 讀取本文，在每個 raw chunk 累加前檢查上限；成功及非 200 回應共用相同讀取流程。
- 僅將上限內的本文交給 JSON parser，保留非 200 可用的 HTTP 狀態碼、`code` 和 `message`。

**Non-Goals:**

- 不解壓或支援 gzip、deflate、brotli、zstd 等 Content-Encoding；Popular API 必須回傳 identity 或未編碼本文。
- 不調整 Atom feed、其他 HTTP 呼叫、timeout、重試策略、PopularArticle 資料模型或熱門文章整理規則。
- 不新增依賴或可調整上限的設定。

## Decisions

### 使用 Content-Length 預檢並以解碼後串流位元組數強制上限

此為初版決策，實作已證明只限制 `iter_bytes()` 產生的 chunk 不足以約束解壓器先行配置的輸出；由下方的原始本文決策取代。保留此標題供已完成任務 1.1 的歷史對照，不再作為本 change 的最終實作契約。

### 請求 identity 編碼並以原始串流位元組強制上限

在 `client.stream("GET", api_url, follow_redirects=True, headers={"Accept-Encoding": "identity"})` 中要求伺服器不壓縮本文。收到 response headers 後，若 `Content-Encoding` 存在且去除空白、忽略大小寫後不等於 `identity`，立即拋出 `PopularApiError`，不呼叫任何本文 iterator。然後檢查 `Content-Length`：只接受 ASCII 十進位數字作為有效值；有效值超過 `MAX_POPULAR_RESPONSE_BYTES = 1 * 1024 * 1024` 時，在讀本文前拒絕。缺少或無效標頭交由實際讀取限制處理。

使用 `response.iter_raw(chunk_size=64 * 1024)` 取得尚未套用 Content-Encoding 解碼的回應本文 bytes。對每一 chunk 先檢查累積長度是否會超過 1 MiB，再加入 `bytearray`；超限拋出 `PopularApiError` 且不附加超限 chunk。HTTPX 文件區分 `iter_raw()`（不套用內容解碼）與 `iter_bytes()`（提供解碼後內容）：https://www.python-httpx.org/quickstart/。

替代方案是繼續用 `iter_bytes()` 或自行支援增量解壓。前者在 decoder 輸出切塊前可能配置大筆解壓結果，不能提供此處需要的記憶體上限；後者需為每種編碼處理增量解壓、輸出上限及錯誤行為，超出 Popular API 的需求。identity-only 會拒絕忽略 `Accept-Encoding` 的伺服器或代理，但對此 JSON API 是最小且可驗證的硬邊界。

### 成功與非 200 回應共用受限本文解析流程

先套用 Content-Encoding 和 Content-Length 檢查，再透過同一個 `iter_raw()` 累積受限本文；狀態碼分支只在本文讀完後決定成功解析或建立 HTTP 錯誤訊息。非 200 錯誤欄位僅從受限本文解析，延續既有 `code`／`message` 擷取及控制字元跳脫。本文超限或 Content-Encoding 不支援時都拋出 `PopularApiError`。HTTP 傳輸錯誤仍傳遞為 `httpx.RequestError`；離開 stream context 時由 HTTPX 關閉回應。

## Implementation Contract

- **Behavior:** fetcher 要求 `Accept-Encoding: identity`。缺少 `Content-Encoding` 或值為 `identity` 時可繼續；任何其他編碼在讀本文前拋出 `PopularApiError`。有效 `Content-Length` 大於 1 MiB，或實際 raw 本文累計超過 1 MiB 時也拋出 `PopularApiError`。本文恰為 1 MiB 時可解析。
- **Interface:** 新增 `MAX_POPULAR_RESPONSE_BYTES` 常數；公開函式簽章及注入 `httpx.Client` 的方式不變。raw 串流 chunk 大小為 64 KiB。
- **Failure modes:** 所有狀態碼共用上限。超限或不支援的內容編碼不解析本文；上限內且 identity 編碼的非 200 JSON 繼續顯示可用 HTTP 狀態、`code` 和 `message`。無效 JSON、HTTP 200 payload 驗證、URL 遮蔽與 `httpx.RequestError` 行為維持既有契約。
- **Acceptance criteria:** `tests/test_popular_fetcher.py` 驗證超長 Content-Length 預檢、缺少／無效 Content-Length 的 raw 串流上限、恰 1 MiB 可解析、壓縮回應在讀取前拒絕、非 200 錯誤資訊保留，以及既有錯誤行為；`uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 通過。
- **In scope:** `src/github_profile/fetchers/popular.py`、`tests/test_popular_fetcher.py` 與 `fetch-popular-articles` 規格。
- **Out of scope:** 解壓支援、其他 fetcher 或 HTTP endpoint、API 資料模型與使用者可調整上限。

## Risks / Trade-offs

- [Risk] 上游或中介服務忽略 `Accept-Encoding: identity` 並回傳 gzip → [Mitigation] 於讀取本文前以 `PopularApiError` 拒絕該回應，不嘗試解壓。
- [Risk] identity 本文可能比壓縮本文耗用更多網路流量 → [Mitigation] 本文仍有 1 MiB 上限；此 fetcher 優先採用可驗證的記憶體界線。
- [Risk] 上游日後合法回應超過 1 MiB → [Mitigation] 上限集中於具名常數並由規格案例記錄，若 API 合約改變再調整規格與測試。
