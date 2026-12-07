## 1. 修正封面驗證成功條件與測試覆蓋

- [x] 1.1 實作「Resolve and verify article cover image」需求並落實「僅接受 HTTP `2xx` 為封面驗證成功，未完成導向的 `3xx` 走既有重試流程」設計：調整修改 `src/github_profile/fetchers/atom.py` 中的 `_resolve_cover_url`，將成功狀態碼條件收緊為 `200 <= status_code < 300`，使未完成導向的 `3xx` 回應不誤判為封面存在並進入既有最多 3 次重試與 `FALLBACK_COVER_URL` fallback 流程；驗證目標：透過 1.2 新增測試案例確認 `302`（無 `Location`）重試與 fallback 行為正確。
- [x] 1.2 [after: 1.1] 於修改 `tests/test_atom_fetcher.py` 補齊「Resolve and verify article cover image」之無 `Location` 標頭 `3xx` 測試案例（包含連續 3 次 `302` 重試後 fallback 至 `FALLBACK_COVER_URL`，以及首次 `302` 後重試回傳 `200 OK` 保留候選 `.webp` 封面 URL），並加上 `# spectra-scenario:` 註解；驗證目標：執行 `uv run pytest tests/test_atom_fetcher.py` 全部通過。

## 2. 品質檢查與整體回歸驗證

- [x] 2.1 [after: 1.2] 執行完整測試套件與靜態檢查，確認無回歸問題與程式風格違規；驗證目標：執行 `uv run pytest` 全數通過且 `uv run ruff check .` 回傳 exit code 0。
