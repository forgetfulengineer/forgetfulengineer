## Problem

`normalize_popular_path` 與 `fetch-popular-articles` 規格對 `//` 前綴與編碼完整 URL 的處理存在矛盾與繞過漏洞：

1. **規格條文與範例矛盾**：規格條文要求拒絕含 `//` 前綴的完整 URL／協定相對路徑，但規格範例表與現有測試卻要求接受 `"//Other//Tool/Unix-imestamp-Conversion/"` 與 `"//AI//%4dy-Post/"` 並摺疊為單斜線路徑。
2. **無點號主機誤判為文章路徑**：`//localhost/AI/post/` 等不含 `.` 的協定相對 URL 會通過驗證，被正規化為 `"/localhost/AI/post/"`。
3. **編碼完整 URL 繞過檢查**：`"https%3A//evil.com/AI/post/"` 與 `"%2F%2Fevil.com/AI/post/"` 在 `unquote` 之前就進行 `scheme`／`//`／`netloc` 檢查，導致 `parsed.scheme` 與 `parsed.netloc` 為空而通過驗證，最終被正規化為 `"/https:/evil.com/AI/post/"` 或 `"/evil.com/AI/post/"`。

## Root Cause

1. 在 `src/github_profile/fetchers/popular.py` 的 `normalize_popular_path` 中，對 `text.startswith("//")` 採用了未記載於規格的 `"." in parsed.netloc` heuristic，僅當 `netloc` 含 `.` 時才拒絕，其餘則以 `urlparse(f"/{text.lstrip('/')}")` 強制改寫為一般路徑。
2. `normalize_popular_path` 僅在 `unquote` 之前對原始輸入呼叫 `urlparse`，未對解碼後字串再檢查 `scheme`、`netloc` 與 `//` 前綴，使得 percent-encoded 的協定或雙斜線可繞過結構檢查。
3. `docs/spectra/specs/fetch-popular-articles/spec.md` 的範例表第 92 行誤將 `"//Other//Tool/Unix-imestamp-Conversion/"` 列為有效重複斜線範例，與同節第 81 行「拒絕 `//` prefix」的條文衝突，進而導致 `tests/test_popular_fetcher.py` 也納入矛盾案例。

## Proposed Solution

1. **嚴格拒絕所有 `//` 開頭與任何 `netloc`**：移除 `"." in parsed.netloc` heuristic 與前導雙斜線重寫邏輯，對齊既有決策（`fetch-popular-articles` / `3. Path 正規化與無效路徑／去重／連續排名規則`），僅保留路徑內部的重複斜線摺疊（如 `"/Other//Tool/Unix-imestamp-Conversion/"`）。
2. **雙階段結構檢查（先解析原字串、再檢查解碼後結構）**：維持先對原始 `text` 呼叫 `urlparse` 並擷取 `parsed.path`（避免先全域 `unquote` 再切 query/fragment 誤截 `%3F`/`%23`），同時對 `decoded_raw = unquote(text).strip()` 執行 `urlparse`；只要原始或解碼後任一方含有非空 `scheme`、`netloc`，或以 `//` 開頭，即回傳 `None`。
3. **同步修正規格範例與測試**：更新 `fetch-popular-articles` 規格範例表，將重複斜線摺疊範例改為單斜線開頭，並補上 `//localhost/AI/post/`、`//Other//Tool/Unix-imestamp-Conversion/` 與編碼完整 URL 的拒絕範例；同步更新 `tests/test_popular_fetcher.py`。

## Success Criteria

- `uv run pytest` 全數通過，且 `normalize_popular_path` 測試覆蓋：`"/Other//Tool/Unix-imestamp-Conversion/" -> "/Other/Tool/Unix-imestamp-Conversion/"`、`"//Other//Tool/Unix-imestamp-Conversion/" -> None`、`"//localhost/AI/post/" -> None`、`"//cdn.example.com/AI/post/" -> None`、`"%2F%2Fevil.com/AI/post/" -> None`、`"https%3A//evil.com/AI/post/" -> None`、`"https%3A%2F%2Fevil.com%2FAI%2Fpost%2F" -> None`。
- `uv run ruff check` 與 `uv run ruff format --check` 皆無錯誤。
- `docs/spectra/specs/fetch-popular-articles/spec.md` 的條文與範例表完全一致，不再出現 `//` 前綴被接受的範例。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - `src/`:
    - Modified: `src/github_profile/fetchers/popular.py`
  - `tests/`:
    - Modified: `tests/test_popular_fetcher.py`
  - New: none
  - Removed: none
