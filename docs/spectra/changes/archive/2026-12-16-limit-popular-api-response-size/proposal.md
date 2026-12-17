## Problem

Popular API fetcher 必須在上游回傳超大本文時避免無限制讀取，且不能讓壓縮回應在解碼階段先耗盡記憶體。原始實作以 `client.get()` 完整緩衝本文；第一次修正改為限制解碼後串流，但 HTTPX 會先解碼每個原始 chunk 再切成 `iter_bytes()` 指定大小，因此仍可能在本文上限檢查前配置巨大的解壓結果。

## Root Cause

`src/github_profile/fetchers/popular.py` 原先以 `client.get()` 和 `response.json()` 讀取完整本文。HTTPX 的 `Response.iter_bytes()` 也會先解碼 Content-Encoding，再將解碼結果切塊；對壓縮炸彈而言，呼叫端的累計上限不能限制解碼器已配置的輸出。

## Proposed Solution

將 Popular API 請求的 `Accept-Encoding` 設為 `identity`，並在讀取本文前拒絕任何非空且非 `identity` 的 `Content-Encoding`。先以有效的 `Content-Length` 預先拒絕超過 1 MiB 的本文，再使用 `response.iter_raw(chunk_size=64 * 1024)` 累計實際回應本文 bytes；缺少或無效的長度標頭仍由實際讀取量限制。成功與非 200 回應共用同一個受限本文；JSON 與非 200 的 `code`／`message` 都只從該本文解析。這避免隱式解壓，讓檢查發生在本文進入 JSON parser 之前。

## Success Criteria

- `tests/test_popular_fetcher.py` 驗證 Content-Length 超限在讀取本文前拋出 `PopularApiError`，且超長數字標頭也不會造成解析例外。
- `tests/test_popular_fetcher.py` 驗證缺少或無效的 Content-Length 時，串流本文超過 1 MiB 會拋出 `PopularApiError`；恰為 1 MiB 的有效 JSON 仍可解析。
- `tests/test_popular_fetcher.py` 驗證非 identity `Content-Encoding` 在讀取本文前被拒絕，且未編碼的非 200 JSON 錯誤仍保留 HTTP 狀態、`code` 和 `message`。
- 既有成功回應、無效 JSON、URL 遮蔽、控制字元跳脫與 `httpx.RequestError` 行為維持規格。
- `uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 通過。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/popular.py`, `tests/test_popular_fetcher.py`
  - New: none
  - Removed: none
