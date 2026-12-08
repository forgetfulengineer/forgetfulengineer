## Context

`src/github_profile/fetchers/atom.py` 中的 `_resolve_cover_url` 負責驗證文章候選封面（`https://forgetfulengineer.github.io/gallery/covers/<slug>.webp`）是否可載入。底層 `_check_cover_status` 雖已對 `HEAD` 與串流 `GET` 設定 `follow_redirects=True`，但當伺服器回傳缺乏 `Location` 標頭的 `3xx`（如 `302`）回應時，`httpx` 會直接回傳該 `3xx` 狀態碼而不拋出例外。目前 `_resolve_cover_url` 以 `200 <= status_code < 400` 判定成功，導致未完成導向的 `3xx` 被誤判為封面存在。

## Goals / Non-Goals

**Goals:**

- 確保 `_resolve_cover_url` 僅將 HTTP `2xx`（`200 <= status_code < 300`）視為封面驗證成功。
- 讓未完成導向的 `3xx` 回應納入既有的有限重試與 `FALLBACK_COVER_URL` fallback 流程。
- 補齊 `tests/test_atom_fetcher.py` 對無 `Location` 標頭 `3xx` 回應（連續失敗後 fallback，以及重試後成功）的測試覆蓋。

**Non-Goals:**

- 不修改 `_check_cover_status` 的 HTTP 方法選擇（`HEAD` 優先、`405` 轉串流 `GET`）或 `follow_redirects=True` 參數設定。
- 不變更 `Article` Pydantic 模型欄位、Atom Feed 解析邏輯或其他 `4xx`/`5xx`/`429` 狀態碼分類規則。

## Decisions

### 1. 僅接受 HTTP `2xx` 為封面驗證成功，未完成導向的 `3xx` 走既有重試流程

- **選擇**：將 `_resolve_cover_url` 的成功判定由 `200 <= status_code < 400` 收緊為 `200 <= status_code < 300`，維持既有 `400 <= status_code < 500 and status_code != 429` 立即 fallback 邏輯，讓未完成導向的 `3xx` 落入既有的警告日誌與最多 `DEFAULT_COVER_MAX_ATTEMPTS`（3 次）重試迴圈，全部失敗後回傳 `FALLBACK_COVER_URL`。
- **理由**：承接討論共識，若上游 CDN 或 Proxy 暫時回傳缺少 `Location` 的異常 `302` 回應，重試有機會於後續嘗試取得 `200`；同時確保永遠不會將未完成導向的 `3xx` 誤判為有效封面，且改動最小、不破壞現有分層與重試機制。
- **替代方案**：將 `3xx` 比照非 `429` 的 `4xx` 立即 fallback（不重試）。雖可於永久錯誤設定時省下 2 次請求，但會喪失對暫時性代理異常的重試容錯，故未採用。

## Implementation Contract

- **Behavior**:
  - 呼叫 `fetch_latest_articles`（內部呼叫 `_resolve_cover_url`）驗證候選封面 URL 時，僅當 `_check_cover_status` 最終回傳 `200 <= status_code < 300` 才採用候選 `.webp` URL。
  - 若 `_check_cover_status` 在 `follow_redirects=True` 下仍回傳 `3xx`（例如缺少 `Location` 標頭的 `302`），`_resolve_cover_url` 記錄 warning 並重試，最多嘗試 `DEFAULT_COVER_MAX_ATTEMPTS`（3 次）；若其中一次重試取得 `2xx` 則採用候選 URL，若 3 次皆未取得 `2xx` 則回傳 `FALLBACK_COVER_URL`（`https://forgetfulengineer.github.io/img/og_image.png`）。
- **Interface / data shape**:
  - `fetch_latest_articles` 與 `_resolve_cover_url` 函式簽章、`Article` 模型欄位及 `FALLBACK_COVER_URL` 常數均維持不變。
- **Failure modes**:
  - 無 `Location` 標頭的 `3xx` 回應不拋出例外、不中斷整批文章抓取，並依上述重試上限安全降級為 `FALLBACK_COVER_URL`。
  - 既有 `404`/`410` 及非 `429` 之 `4xx` 仍於首次嘗試立即 fallback；`429`、`5xx` 與 `httpx.RequestError` 仍最多嘗試 3 次後 fallback。
- **Acceptance criteria**:
  - `tests/test_atom_fetcher.py` 新增測試驗證連續 3 次 `302`（無 `Location`）會執行 3 次請求並 fallback 至 `FALLBACK_COVER_URL`，且先 `302`（無 `Location`）後 `200` 會保留候選 `.webp` URL。
  - `uv run pytest` 全數通過，`uv run ruff check .` 無 lint 錯誤。
- **Scope boundaries**:
  - In scope：`src/github_profile/fetchers/atom.py` 中 `_resolve_cover_url` 的成功狀態碼範圍判斷，以及 `tests/test_atom_fetcher.py` 對應測試。
  - Out of scope：`Article` 模型、Feed 本體抓取 `_fetch_and_build_articles`、`_check_cover_status` 重導向設定。

## Risks / Trade-offs

- [伺服器永久回傳無 `Location` 之 `302` 時會多發 2 次請求] → 單次執行最多僅驗證 5 篇文章且重試上限為 3 次，延遲影響極低，並保留對暫時性代理異常的恢復能力。
