## Problem

Popular API 的 redirect 由 HTTPX 自動跟隨時，中間 redirect response 不會交給 fetcher 的本文檢查。若中間回應帶有超過 1 MiB 的 `Content-Length`、串流本文超限，或使用非 `identity` 的 `Content-Encoding`，fetcher 仍可能先發出下一個 request，未能在 redirect 鏈的每一跳套用既有限制。

## Root Cause

`_fetch_and_build_popular_articles()` 以 `client.stream(..., follow_redirects=True)` 讓 HTTPX 自動處理整條 redirect 鏈，之後才對最終 response 呼叫 `_read_bounded_response_body()`。因此只有最終 response 的編碼與本文大小受到 fetcher 檢查。

## Proposed Solution

改由 fetcher 逐跳處理 Popular API redirect：停用單次請求的自動跟隨，對每個 response 先執行既有 bounded-body 檢查，再依 HTTPX 提供的下一個 request 決定是否繼續。每跳保留 `Accept-Encoding: identity`，並在送出下一跳前關閉目前 response。使用 `client.max_redirects` 限制跳數，超限時維持 HTTPX 的 `TooManyRedirects` 錯誤語意。最終 response 仍沿用既有狀態碼、本文及 JSON 處理。

## Non-Goals (optional)

- 不改 Atom Feed 的 fetcher 行為；只更新其正式規格中跟隨 redirect 的描述。
- 不改 Popular API JSON 解析、路徑正規化、錯誤分類或重試策略。
- 不支援 gzip、deflate、brotli、zstd 等非 identity 編碼。

## Success Criteria

- `tests/test_popular_fetcher.py` 證明有效 redirect 可成功解析，且超大 `Content-Length`、串流本文超限或非 identity 編碼的中間 response 不會觸發下一跳。
- 同一測試模組證明 redirect 超限會產生 HTTPX `TooManyRedirects`，並確認每個 response 在下一跳送出前已關閉。
- `tests/test_popular_fetcher.py` 與 `tests/test_atom_fetcher.py` 通過；Popular API 直接 response 的既有編碼與本文大小檢查仍有效。
- 兩份正式規格明確記錄 API 與 Feed 的 redirect 行為，其中只有 Popular API 要求逐跳檢查本文。

## Impact

- Affected specs: `fetch-popular-articles`, `fetch-latest-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/popular.py`, `tests/test_popular_fetcher.py`, `docs/spectra/specs/fetch-popular-articles/spec.md`, `docs/spectra/specs/fetch-latest-articles/spec.md`
  - New: none
  - Removed: none
