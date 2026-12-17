## 1. 實作與回歸測試

- [x] 1.1 完成「Normalize and deduplicate article paths」規格及設計決策「在正規化器的解碼 segments 階段拒絕空白」、「保留既有熱門文章整理行為」：在 `normalize_popular_path()` 拒絕解碼後含 whitespace 的 path segments，並新增測試證明 `%09`、segment 尾端 `%20` 會被拒絕、整體首尾空白仍裁切、query/fragment 空白不影響有效 path，且 fetcher 略過無效項目後保留有效文章與連續 rank；目標檔案：修改 `src/github_profile/fetchers/popular.py`、`tests/test_popular_fetcher.py`。驗證：檢視實作與對應測試涵蓋所有列出的輸入及輸出；測試執行由 2.1 驗收。

## 2. 驗收

- [x] 2.1 [after: 1.1] 執行 `uv run pytest tests/test_popular_fetcher.py tests/test_popular_article_model.py`，確認兩個測試模組通過，且有效文章在略過空白路徑後仍以連續 rank 回傳。

