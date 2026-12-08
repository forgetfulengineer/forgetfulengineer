## 1. 補齊 Content-Location 基底解析測試

- [x] 1.1 在 `tests/test_atom_fetcher.py` 補齊 `Fetch Atom feed over HTTP` 的相對連結基底解析測試：涵蓋回應帶有相對 `Content-Location` 與絕對 `Content-Location` 標頭時優先以其解析為絕對 URI 後的基底解析相對 `<link>`，以及 `Content-Location` 僅含空白時退回使用最終回應 URL 的行為（標註 `# spectra-scenario: fetch-latest-articles / Relative entry link resolved against Content-Location header`）；驗證：`uv run pytest tests/test_atom_fetcher.py` 全數通過。

## 2. 品質檢查與規格驗證

- [x] 2.1 [after: 1.1] 執行專案靜態檢查與完整測試套件，確認新增測試與既有程式無 lint、格式或回歸問題；驗證：`uv run ruff check .`、`uv run ruff format --check .` 與 `uv run pytest` 全數通過。
- [x] 2.2 [after: 1.1] 執行 Spectra 規格驗證與一致性分析，確認 `Fetch Atom feed over HTTP` 變更與測試覆蓋一致；驗證：`spectra validate "align-content-location-base-spec"` 通過且 `spectra analyze "align-content-location-base-spec" --json` 無 Critical 或 Warning。
