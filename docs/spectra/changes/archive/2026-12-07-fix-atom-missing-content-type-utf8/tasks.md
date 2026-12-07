## 1. 實作預設 Content-Type 標頭與編碼修正

- [x] 1.1 在修改 `src/github_profile/fetchers/atom.py` 的 `_build_feed_response_headers` 中實作「缺少 Content-Type 時補上無 charset 的 application/xml 預設標頭」（對應 `Fetch Atom feed over HTTP` 需求）：當原 HTTP 回應缺少或僅含空白的 `Content-Type` 時，將 `headers["content-type"]` 設為 `"application/xml"`（不含 `charset`），同時完整保留既有的非空 `Content-Type` 與絕對 `content-location` 基底 URI；驗證目標：執行 `uv run pytest tests/test_atom_fetcher.py` 確認既有與新增測試皆通過且無回歸。

## 2. 補充單元測試與品質檢查

- [x] 2.1 [after: 1.1] 在修改 `tests/test_atom_fetcher.py` 中新增針對 `Fetch Atom feed over HTTP` 的測試案例，驗證無 HTTP `Content-Type` 標頭且無 `<?xml ...?>` 宣告的 UTF-8 中文 Atom Feed 可正確解碼為無亂碼的 `Article`（涵蓋 `title`、分類與標籤），並確認空白 `Content-Type`、`iso-8859-1` XML 宣告與相對 `<link>` 基底解析行為維持正常；驗證目標：執行 `uv run pytest tests/test_atom_fetcher.py` 全數通過。
- [x] 2.2 [after: 1.1, 2.1] 執行完整測試套件與靜態檢查（無檔案修改），確認程式碼風格與型別規範無誤；驗證目標：執行 `uv run pytest` 與 `uv run ruff check src tests` 皆回傳退出碼 `0`。
