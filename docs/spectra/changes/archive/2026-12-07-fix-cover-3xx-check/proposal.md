## Problem

文章封面存在性驗證在收到未完成導向的 HTTP `3xx` 回應（例如缺少 `Location` 標頭的 `302 Found`）時，會誤判候選封面 URL 存在並直接回傳該 URL，導致 `Article.cover` 可能指向無法實際載入封面的位址，且未觸發既有的重試與預設封面 fallback 機制。

## Root Cause

`src/github_profile/fetchers/atom.py` 中的 `_resolve_cover_url` 以 `200 <= status_code < 400` 作為封面存在性檢查的成功條件。雖然底層 `_check_cover_status` 已於 `HEAD` 與串流 `GET` 請求設定 `follow_redirects=True`，但當伺服器回傳缺乏 `Location` 標頭的 `3xx` 轉址回應時，`httpx` 會直接回傳該 `3xx` 狀態碼而不拋出例外，進而通過 `status_code < 400` 檢查。

## Proposed Solution

將 `_resolve_cover_url` 的成功狀態碼判定收緊為僅接受 HTTP `2xx`（`200 <= status_code < 300`）。當 `_check_cover_status` 回傳未完成導向的 `3xx` 狀態碼時，不再視為成功，而是由既有的失敗重試迴圈記錄 warning 並重試最多 `DEFAULT_COVER_MAX_ATTEMPTS`（3 次）；若後續重試取得 `2xx` 則保留候選封面 URL，若仍失敗則回傳 `FALLBACK_COVER_URL`。

## Success Criteria

- 在 `tests/test_atom_fetcher.py` 中，當候選封面 URL 連續 3 次回傳缺少 `Location` 標頭的 `302` 回應時，確認重試 3 次並最終 fallback 至 `https://forgetfulengineer.github.io/img/og_image.png`。
- 在 `tests/test_atom_fetcher.py` 中，當候選封面 URL 前次嘗試回傳缺少 `Location` 標頭的 `302`、後續重試回傳 `200 OK` 時，確認保留候選 `.webp` 封面 URL。
- 執行 `uv run pytest` 全數測試通過，且 `uv run ruff check .` 無錯誤。

## Impact

- Affected specs: `fetch-latest-articles`
- Affected code:
  - Modified:
    - `src/`：`src/github_profile/fetchers/atom.py`
    - `tests/`：`tests/test_atom_fetcher.py`
  - New: 無
  - Removed: 無
