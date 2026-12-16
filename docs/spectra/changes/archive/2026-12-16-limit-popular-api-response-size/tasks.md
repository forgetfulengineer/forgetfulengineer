## 1. 限制並驗證 Popular API 回應本文

- [x] 1.1 實作「Fetch Popular API over HTTP」：在 `src/github_profile/fetchers/popular.py` 以 `MAX_POPULAR_RESPONSE_BYTES`、`Content-Length` 預檢及解碼後分塊讀取限制成功與非 200 回應，並讓「使用 Content-Length 預檢並以解碼後串流位元組數強制上限」和「成功與非 200 回應共用受限本文解析流程」的設計決策落實；在 `tests/test_popular_fetcher.py` 加入標頭超限、缺少標頭時串流超限、壓縮解碼後超限與非 200 上限內錯誤資訊測試。完成時超限回應會立即以 `PopularApiError` 中止，既有成功、JSON 錯誤、URL 遮蔽、錯誤欄位跳脫及 `httpx.RequestError` 行為維持；驗證：檢視新增測試涵蓋 1 MiB 邊界和兩種超限來源，並執行相關 `pytest` 測試。

## 2. 執行完整檢查

- [x] 2.1 [after: 1.1] 確認 Popular API 大小限制完成後整個專案仍符合程式風格且測試通過；驗證：`uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 全部成功。

## 3. 封鎖 HTTP Content-Encoding 的未受限解壓

- [x] 3.1 [after: 1.1] 落實「請求 identity 編碼並以原始串流位元組強制上限」及「成功與非 200 回應共用受限本文解析流程」：`fetch_popular_articles` 傳送 `Accept-Encoding: identity`，遇到非 `identity` 的 `Content-Encoding` 時在讀取本文前拋出 `PopularApiError`，並以 `iter_raw(chunk_size=64 * 1024)` 限制上限內的 raw 本文。修改 `src/github_profile/fetchers/popular.py` 與 `tests/test_popular_fetcher.py`；測試確認 request header、gzip 回應在讀取前拒絕、1 MiB 邊界、缺少／無效 Content-Length 的串流上限及既有非 200 錯誤資訊。驗證：相關 `pytest` 測試通過，並檢視每個新測試的觀察值對應規格 THEN。

## 4. 驗證補強後的完整專案

- [x] 4.1 [after: 3.1] 確認 identity-only 回應限制完成後專案風格與所有測試仍通過；驗證：`uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 全部成功。
