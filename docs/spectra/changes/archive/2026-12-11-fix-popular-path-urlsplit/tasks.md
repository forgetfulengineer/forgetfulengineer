## 1. 路徑正規化核心修正

- [x] 1.1 在 `src/github_profile/fetchers/popular.py`（Modified）中實作「Normalize and deduplicate article paths」需求：依「1. 改用 `urlsplit` 取代 `urlparse` 以保留路徑尾段分號參數」，將 `normalize_popular_path` 的 `urlparse` 替換為 `urllib.parse.urlsplit`，使 `"/AI/post;v=1"` 與 `"/AI/post%3Bv=1"` 均保留尾段分號參數並維持雙階段 `scheme`／`netloc` 與 `?query`／`#fragment` 剝除檢查；驗證目標：執行 `uv run pytest tests/test_popular_fetcher.py -k test_normalize_popular_path_cases` 確認通過。
- [x] 1.2 [after: 1.1] 在 `src/github_profile/fetchers/popular.py`（Modified）中依「2. 重組路徑段前重新編碼 `?` 與 `#` 以保留 `%3F`／`%23` 語意」，於 `normalize_popular_path` 組合 `f"/{'/'.join(safe_segments)}/"` 前將每個 segment 內的字面 `?` 與 `#` 重新編碼為 `%3F` 與 `%23`，確保 `%3F`／`%23` 不會還原為字面分隔符；驗證目標：執行 `uv run pytest tests/test_popular_fetcher.py -k test_normalize_popular_path_cases` 確認通過。

## 2. 單元測試擴充與品質驗證

- [x] 2.1 [after: 1.2] 在 `tests/test_popular_fetcher.py`（Modified）的 `test_normalize_popular_path_cases` 補充對照案例：驗證 `"/AI/post;v=1"`、`"/AI/post%3Bv=1"`、`"/AI/post;v=1?q=1#top"` 皆正規化為 `"/AI/post;v=1/"`，且 `"/AI/post%3Fx=1/"` 與 `"/AI/post%23top/"` 分別保留編碼分隔符輸出 `"/AI/post%3Fx=1/"` 與 `"/AI/post%23top/"`；驗證目標：執行 `uv run pytest` 全數通過。
- [x] 2.2 [after: 2.1] 執行專案程式碼風格與完整測試套件驗證：依序執行 `uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest`，確認所有檢查與測試皆退出碼為 `0` 且無警告或格式錯誤。
