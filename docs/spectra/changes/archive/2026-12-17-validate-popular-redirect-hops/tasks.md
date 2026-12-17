## 1. Popular API 逐跳處理

- [x] 1.1 實作「逐跳讀取並在送出下一跳前關閉 response」、「手動維持 HTTPX redirect 上限與錯誤類別」及「每個 redirect request 保留 identity 編碼要求」：`Fetch Popular API over HTTP` 契約要求 Popular API 每一跳先通過 `Content-Encoding`、`Content-Length` 與 raw body 1 MiB 檢查並關閉 response，才發出下一 request；超限或非 identity 中間 response 不會觸發下一跳，超過 `client.max_redirects` 時拋出 `httpx.TooManyRedirects`，最終 response 沿用現有處理。新增 `tests/test_popular_fetcher.py` 回歸測試。與 `Fetch Atom feed over HTTP` 契約一致，Atom Feed 跟隨 redirect 並解析最終 response。驗證：內容審查確認覆蓋正常 redirect、中間回應 oversized `Content-Length`、串流超限、gzip、redirect 超限、response 關閉及直接 response；delta specs 完整保留兩項既有 requirement 的其餘條款。

## 2. 驗收

- [x] 2.1 [after: 1.1] 執行 `uv run pytest tests/test_popular_fetcher.py tests/test_atom_fetcher.py`；驗證：兩個測試模組全部通過，且各 redirect 壞中間回應的測試確認 redirect target 未被請求。
