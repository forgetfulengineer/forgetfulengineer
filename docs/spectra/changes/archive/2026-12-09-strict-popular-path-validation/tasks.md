## 1. 路徑驗證實作與測試更新

- [x] 1.1 修改 `src/github_profile/fetchers/popular.py` 的 `normalize_popular_path`，落實「嚴格拒絕所有雙斜線前綴與任何非空主機名稱」與「雙階段結構檢查並保留先解析後解碼路徑擷取」，以滿足 `Normalize and deduplicate article paths` 需求：移除 `"." in parsed.netloc` heuristic 與前導雙斜線重寫邏輯，改為先解析原始 `text`、再對 `decoded_raw = unquote(text).strip()` 執行 `urlparse` 檢查，只要任一方含非空 `scheme`、`netloc` 或以 `//` 開頭即回傳 `None`（保留從原 `parsed.path` 解碼並摺疊內部重複斜線）；驗證：`uv run pytest tests/test_popular_fetcher.py` 確認無效 URL／`//` 前綴被拒絕且合法路徑正常正規化。
- [x] 1.2 [after: 1.1] 修改 `tests/test_popular_fetcher.py` 的 `test_fetch_popular_articles_normalizes_and_deduplicates_equivalent_paths` 與 `test_normalize_popular_path_cases`：將重複斜線案例改為單斜線開頭（`"/AI//%4dy-Post/"`、`"/Other//Tool/Unix-imestamp-Conversion/"`），並新增 `"//Other//Tool/Unix-imestamp-Conversion/"`、`"//localhost/AI/post/"`、`"%2F%2Fevil.com/AI/post/"`、`"https%3A//evil.com/AI/post/"`、`"https%3A%2F%2Fevil.com%2FAI%2Fpost%2F"` 回傳 `None` 的測試案例；驗證：`uv run pytest tests/test_popular_fetcher.py` 全數通過。

## 2. 規格文件對齊

- [x] 2.1 修改 `docs/spectra/specs/fetch-popular-articles/spec.md` 中 `Normalize and deduplicate article paths` 的條文與範例表，將重複斜線範例改為 `"/Other//Tool/Unix-imestamp-Conversion/"` 並補上 `//localhost/AI/post/`、`//Other//Tool/Unix-imestamp-Conversion/` 與編碼完整 URL 為 `skipped (invalid)` 的範例（不修改 `docs/spectra/changes/archive/`）；驗證：內容審閱確認條文與範例表一致且無接受 `//` 前綴的範例。

## 3. 整合驗證

- [x] 3.1 [after: 1.1, 1.2, 2.1] 執行專案靜態檢查與完整測試套件以確認無格式錯誤、Lint 警告或回歸；驗證：`uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 皆以退出碼 `0` 通過。
