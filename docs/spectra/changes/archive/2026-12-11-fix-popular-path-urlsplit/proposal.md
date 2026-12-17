## Problem

`normalize_popular_path` 目前在正規化 Popular API 文章路徑時存在兩個行為缺陷：
1. 輸入尾段帶有分號參數（如 `"/AI/post;v=1"`）時，尾段 `;v=1` 會被剝除而變成 `"/AI/post/"`；但編碼等價路徑 `"/AI/post%3Bv=1"` 卻會輸出 `"/AI/post;v=1/"`，導致相同語意的路徑無法正確去重。
2. 輸入包含百分號編碼分隔符 `%3F` 或 `%23`（如 `"/AI/post%3Fx=1/"`、`"/AI/post%23top/"`）時，輸出會直接還原為字面 `?` 與 `#`（`"/AI/post?x=1/"`、`"/AI/post#top/"`），若下游再次將該路徑當作 URL 解析，會被誤判為 query 或 fragment 而截斷路徑。

## Root Cause

1. `src/github_profile/fetchers/popular.py` 的 `normalize_popular_path` 使用 `urllib.parse.urlparse`（依 RFC 1808），會將路徑最後一段中的 `;...` 拆入 `params` 屬性，使 `parsed.path` 遺失尾段 `;params`。
2. `normalize_popular_path` 在 `urlparse` 切出 `parsed.path` 後直接執行 `unquote(parsed.path)`，並未將原本屬於路徑字元的 `%3F`、`%23` 重新編碼，便直接以 `f"/{'/'.join(segments)}/"` 組合回傳。

## Proposed Solution

1. 將 `src/github_profile/fetchers/popular.py` 中 `normalize_popular_path` 的 `urlparse` 替換為 `urlsplit`（依 RFC 3986 不再獨立解析 `;params`，同時維持剝除 `?query`、剝除 `#fragment` 與檢查 `scheme`／`netloc` 的行為）。
2. 維持先 `urlsplit`、再 `unquote(parsed.path)` 與分段檢查 `.`／`..` 的流程，並在最終組合 `f"/{'/'.join(safe_segments)}/"` 前，將每個 segment 中的字面 `?` 與 `#` 重新編碼為 `%3F` 與 `%23`。
3. 更新 `fetch-popular-articles` 規格與 `tests/test_popular_fetcher.py` 測試案例，驗證分號參數保留與 `%3F`／`%23` 編碼保留行為。

## Success Criteria

- `uv run pytest` 全數通過，且 `tests/test_popular_fetcher.py` 中的 `test_normalize_popular_path_cases` 驗證：
  - `"/AI/post;v=1"` 與 `"/AI/post%3Bv=1"`（含搭配 `?q=1#top`）皆正規化為 `"/AI/post;v=1/"`。
  - `"/AI/post%3Fx=1/"` 正規化為 `"/AI/post%3Fx=1/"`、`"/AI/post%23top/"` 正規化為 `"/AI/post%23top/"`。
- `uv run ruff check` 與 `uv run ruff format --check` 通過無錯誤。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - `src/`:
    - Modified: `src/github_profile/fetchers/popular.py`
  - `tests/`:
    - Modified: `tests/test_popular_fetcher.py`
  - New: none
  - Removed: none
