## 1. 錯誤訊息安全處理與回歸驗證

- [x] 1.1 實作「無效 JSON 錯誤只顯示遮罩後的 URL」與「非 200 API 欄位以 repr 格式呈現」：符合 `Fetch Popular API over HTTP` 規格，讓無效 JSON 的 `PopularApiError` 僅顯示 scheme、hostname（含 port）及 path，並在 URL 無法安全解析時使用固定遮罩字串；非 200 的 `code`、`message` 以 `!r` 跳脫控制字元。於 `src/github_profile/fetchers/popular.py` 實作，並在 `tests/test_popular_fetcher.py` 加入憑證 URL 與換行／carriage return 的回歸測試；驗證方式為檢視測試斷言，並執行 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 全數通過。
