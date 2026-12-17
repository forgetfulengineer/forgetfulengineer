## Context

Popular API fetcher 已在 response 上檢查 `Content-Encoding`、有效 `Content-Length` 與實際 raw body 的 1 MiB 上限，但目前 `follow_redirects=True` 讓 HTTPX 自動處理中間回應。這使中間 response 未經 `_read_bounded_response_body()` 即可能發出下一跳。Atom fetcher 現行呼叫點則已傳入 `follow_redirects=True`；其正式規格仍寫成不跟隨 redirect，造成規格與實作不一致。

HTTPX 的 `Response.next_request` 提供 redirect 後續 request；`Client.send(..., stream=True, follow_redirects=False)` 可單獨取得串流 response。`Client.max_redirects` 是 redirect response 數量上限，超限例外為 `httpx.TooManyRedirects`。

## Goals / Non-Goals

**Goals:**

- Popular API 每一跳都先套用既有 Content-Encoding 與 1 MiB raw body 檢查，通過後才送出下一 request。
- 每跳要求 `Accept-Encoding: identity`，並在下一跳送出前關閉前一個 response。
- 沿用注入之 `client.max_redirects` 上限及 `httpx.TooManyRedirects` 類別；最終 response 維持原狀態碼、本文與 JSON 處理。
- 修正 Popular API 與 Atom Feed 正式規格，使其記錄各自的 redirect 行為。

**Non-Goals:**

- 不修改 Atom fetcher 程式行為、API payload parsing、文章正規化、timeout 或重試政策。
- 不支援非 identity Content-Encoding，也不變更現有直接 response 的本文上限。

## Decisions

### 逐跳讀取並在送出下一跳前關閉 response

對初始 URL 建立 request，使用 `client.send(..., stream=True, follow_redirects=False)` 逐一取得 response。每個 response 都置於 context manager 中；先呼叫 `_read_bounded_response_body()`，只有成功後才讀取 `response.next_request`。在離開 context、關閉 response 後，才送出下一個 request。最終 response 讀取完後沿用現有狀態碼分支與 JSON 解析。

替代方案是保留 HTTPX 自動 redirect 後檢查 `response.history`，但 history response 已在自動跟隨過程中被消耗／關閉，不能在發出下一跳之前執行 body gate，因此不符合順序要求。

### 手動維持 HTTPX redirect 上限與錯誤類別

每取得一個 `next_request`，以已跟隨的 redirect 數與 `client.max_redirects` 比較；超出上限時 raise `httpx.TooManyRedirects` 並帶上觸發超限的 request。這保留 HTTPX 對呼叫端可見的錯誤類別與允許跳數，同時把 body 檢查放在下一跳送出前。中間 response 本文若先違反既有限制，`PopularApiError` 先於 redirect 超限錯誤發生，因為該 response 必須先通過 body gate 才能考慮後續 request。

替代方案是另設 redirect 上限或使用硬編碼常數；不採用，因注入 client 的 `max_redirects` 是既有設定來源。

### 每個 redirect request 保留 identity 編碼要求

初始 request 設定 `Accept-Encoding: identity`；由 `response.next_request` 產生的每一個 redirect request 在送出前也明確設定同一標頭，以免跨主機或其他 redirect request 建構細節改變本文編碼契約。各 response 均呼叫同一 bounded-body helper，因此編碼檢查、有效長度預檢與 raw 串流上限完全一致。

此設計延續 `limit-popular-api-response-size` /「請求 identity 編碼並以原始串流位元組強制上限」決策的本文防護；它取代該決策中以自動跟隨 redirect 的請求寫法，因自動跟隨無法在中間 response 與下一跳之間執行檢查。

## Implementation Contract

- Popular API 可見結果：有效 redirect 最終仍照常解析並回傳 `PopularArticle`；每個中間及最終 response 都須先通過既有 `PopularApiError` 編碼／大小檢查。
- 每跳的請求使用同一注入 `httpx.Client`，保留 client 設定與 connection pool；response 以串流模式取得並在離開該跳前關閉。下一跳來自 HTTPX 的 `response.next_request`。
- 中間 response 的 `Content-Encoding` 非 identity、有效 `Content-Length` 大於 1 MiB、或 raw 串流將超過 1 MiB 時，必須拋出 `PopularApiError`，且不得發出下一跳。
- redirect 數達到 `client.max_redirects` 後若仍有下一 request，必須拋出 `httpx.TooManyRedirects`，並停止後續請求。不得自行轉成 `PopularApiError`。
- 每跳 response 在下一跳發送前必須關閉，包括 body 檢查拋錯及 redirect 超限路徑。
- 驗收由 `tests/test_popular_fetcher.py` 覆蓋正常 redirect、中間 response 大小與編碼拒絕、redirect 上限、response 關閉，以及直接 response 舊行為；`tests/test_atom_fetcher.py` 確認 Atom redirect 規格仍符合既有實作。
- Scope：執行期程式與測試只改 Popular API fetcher；Atom fetcher 不改。兩份 delta spec 更新 Popular API 與 Atom Feed 的 redirect 契約，並將同一契約回填正式規格。

## Risks / Trade-offs

- [逐跳控制需要自行計數] → 以 `client.max_redirects` 為唯一上限來源，並以 `httpx.TooManyRedirects` 保持呼叫端錯誤類別；測試涵蓋邊界跳數。
- [redirect request 可能跨 origin] → 使用 HTTPX 產生的 `next_request` 保留其 redirect 語意，且每跳重新套用 identity 標頭；不自行解析或拼接 `Location`。
