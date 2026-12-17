## 1. 實作與回歸測試

- [x] 1.1 完成 `Fetch Popular API over HTTP` 規定的深層 JSON 錯誤轉換：修改 `src/github_profile/fetchers/popular.py`，使非 200 解析失敗回退為僅含 HTTP 狀態碼的 `PopularApiError`，HTTP 200 解析失敗則保留遮罩 URL 格式；在 `tests/test_popular_fetcher.py` 為兩條路徑加入回歸測試，驗證目標為 `uv run pytest tests/test_popular_fetcher.py` 通過且測試確認例外型別與訊息。
