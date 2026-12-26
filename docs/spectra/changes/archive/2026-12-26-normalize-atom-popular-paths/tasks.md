## 1. Atom 與協調器路徑正規化及重複項選取實作

- [x] 1.1 修改 `src/github_profile/fetchers/atom.py`，實作 Canonicalize Atom Feed paths and select newest duplicate：在 `fetch_articles_by_paths` 同步正規化輸入查詢路徑集合（複用 `normalize_popular_path` 並略過 `None`），並於 `_fetch_articles_by_paths` 複用 `normalize_popular_path` 作為 Atom 與協調器的唯一 Canonical Path 正規化器建立索引鍵，同時以嚴格大於比較 `published_at` 選取重複 Canonical Path 的最新 entry（時間相同時維持 Feed 先出現者之穩定順序，且保留 `Article.url` 原樣）；驗證方式：`uv run pytest tests/test_atom_fetcher.py` 通過。
- [x] 1.2 修改 `src/github_profile/fetchers/popular_articles.py`，在 `fetch_popular_article_results` 建立 `atom_by_path` 索引時複用 `normalize_popular_path` 作為 Atom 與協調器的唯一 Canonical Path 正規化器（對 `urlsplit(str(article.url)).path` 正規化並略過 `None`），確保 decoded Unicode 與 percent-encoded Unicode 熱門路徑可正確命中 Atom metadata 且維持 Popular API 排名順序；驗證方式：`uv run pytest tests/test_popular_articles.py` 通過。

## 2. 單元測試補齊

- [x] 2.1 [after: 1.1] 修改 `tests/test_atom_fetcher.py`，新增測試驗證 `fetch_articles_by_paths` 的 Canonicalize Atom Feed paths and select newest duplicate 行為：涵蓋 percent-encoded Unicode URL 與 decoded Unicode 查詢路徑命中、大小寫保留與 `%3F`／`%23` 保留字元規則、舊 entry 在前新 entry 在後時回傳最新 `title`／`published`／`categories`／`tags`、`published_at` 相同時保留先出現者，以及不同 canonical path 不會錯誤合併；驗證方式：`uv run pytest tests/test_atom_fetcher.py` 全數通過。
- [x] 2.2 [after: 1.1, 1.2] 修改 `tests/test_popular_articles.py`，新增測試驗證 `fetch_popular_article_results` 在 `PopularArticle.path` 為 decoded Unicode、Atom entry URL 為 percent-encoded Unicode 時命中 `metadata_source == "atom"` 且不觸發 Algolia 查詢，並驗證大小寫與 `%3F`／`%23` 保留字元一致且不影響 Popular API 排名與輸出順序；驗證方式：`uv run pytest tests/test_popular_articles.py` 全數通過。

## 3. 整合與品質檢查

- [x] 3.1 [after: 2.1, 2.2] 執行完整測試套件與靜態檢查，確認所有既有與新增測試及程式碼風格皆符合專案標準；驗證方式：`uv run pytest` 與 `uv run ruff check src tests` 皆以 exit code 0 通過。
