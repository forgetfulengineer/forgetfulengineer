## Problem

Popular API 回應本文若是足以讓 `json.loads` 遞迴過深的 JSON，呼叫端會收到裸露的 `RecursionError`，而非既有的 `PopularApiError`。HTTP 200 與非 200 回應都可能發生；非 200 時也無法保留 `HTTP {status_code}` 回退訊息。

## Root Cause

`src/github_profile/fetchers/popular.py` 的 `_build_api_error_message()` 與 HTTP 200 JSON 解析區塊只捕捉 `ValueError`。深層 JSON 會使 `json.loads` 丟出 `RecursionError`，因此越過現有錯誤轉換。

## Proposed Solution

將 `RecursionError` 納入這兩處 JSON 解析錯誤處理。非 200 本文無法解析時，繼續只以 `HTTP {status_code}` 建立 `PopularApiError` 訊息；HTTP 200 本文無法解析時，轉成既有格式的 `PopularApiError`，訊息只含遮罩後的請求 URL。以深層巢狀 JSON 測試兩條路徑。

## Non-Goals

不調整回應本文大小限制、redirect 行為、路徑正規化，也不擴大其他錯誤轉換範圍。

## Success Criteria

- `tests/test_popular_fetcher.py` 的 HTTP 200 深層 JSON 測試確認呼叫拋出 `PopularApiError`，不逸出 `RecursionError`，且錯誤訊息保留遮罩後 URL 格式。
- `tests/test_popular_fetcher.py` 的非 200 深層 JSON 測試確認呼叫拋出 `PopularApiError`，錯誤內容解析失敗時訊息保留 `HTTP {status_code}` 回退內容。
- `uv run pytest tests/test_popular_fetcher.py` 通過。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/popular.py`, `tests/test_popular_fetcher.py`
  - New: none
  - Removed: none
