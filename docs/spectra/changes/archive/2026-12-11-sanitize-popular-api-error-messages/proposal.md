## Problem

當呼叫端以含 URL userinfo 或 query 憑證的 `api_url` 呼叫 `fetch_popular_articles`，端點若回傳無效 JSON，`PopularApiError` 目前會帶出完整 URL，可能使日誌或錯誤回報暴露憑證。非 200 回應中的 `code` 與 `message` 若含換行或其他控制字元，也會原樣進入例外訊息，造成訊息格式被拆行或混淆。HTTP 200 業務錯誤已用 `!r` 呈現欄位，處理方式不一致。

## Root Cause

`src/github_profile/fetchers/popular.py` 在無效 JSON 分支直接將 `api_url` 插入 `PopularApiError`；`_build_api_error_message` 則僅對非 200 的 `code`、`message` 呼叫 `strip()`，不會跳脫欄位中的控制字元。

## Proposed Solution

為錯誤訊息建立安全的 URL 表示，只保留 scheme、hostname（含 port）與 path，省略 userinfo、query 與 fragment，並用於無效 JSON 的錯誤訊息。非 200 錯誤中的 `code` 與 `message` 改以 `!r` 格式化，讓換行及控制字元以跳脫形式出現。新增回歸測試確認憑證不會出現在例外訊息，且遠端錯誤欄位不會原樣含有換行或 carriage return。

## Non-Goals (optional)

- 不改變 `PopularApiError` 類型、HTTP 狀態判斷、網路例外傳遞或 API 資料解析行為。
- 不調整其他 fetcher 的 URL 或錯誤訊息處理。
- 不修改日誌系統或加入通用敏感資訊遮罩框架。

## Success Criteria

- 新增無效 JSON 回歸測試：使用 `https://user:secret@example.com/api?token=abc`，確認 `PopularApiError` 訊息保留 `https://example.com/api`，且不含 `secret` 或 `token=abc`。
- 新增非 200 回歸測試：錯誤欄位含 `\n`、`\r` 時，確認例外訊息不含原始換行或 carriage return，並呈現跳脫後內容。
- `uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 全數通過。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/popular.py`, `tests/test_popular_fetcher.py`
  - New: none
  - Removed: none
