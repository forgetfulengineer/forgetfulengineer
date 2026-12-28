## Problem

熱門文章路徑含多層百分比編碼時，重複正規化可能改變路徑或使其無效。例如 `/Topic/100%2520done/` 首次變成 `/Topic/100%20done/`，再次正規化因空白而被拒絕。直接傳入 `/AI/%70ost/` 時，即使 Atom 找到 `/AI/post/`，協調器仍可能查詢 Algolia 並回傳錯誤的 metadata_source。

## Root Cause

`normalize_popular_path()` 解碼後未重新編碼字面百分比。協調器以正規化後的 Atom 路徑建立索引，卻以原始 `item.path` 判斷未命中及查找結果。

## Proposed Solution

將字面百分比編碼為 `%25`，維持既有 `%3F`、`%23` 規則。協調器以共用正規化器產生比對鍵，僅將有效且 Atom 未命中的路徑送往 Algolia，並保留每筆原始路徑、排名及順序。

## Success Criteria

- 正規化參數化測試證明有效路徑具冪等性，且 `%20` 解碼為空白時仍拒絕。
- Atom 與協調器測試證明雙重編碼路徑可命中，且 `/AI/%70ost/` 命中 Atom 時不送 Algolia 請求。
- 測試確認 Algolia 未命中補查使用相同比對鍵，輸出保留原始 path、rank 與順序。
- 指定的四組 pytest、Ruff lint 與格式檢查通過。

## Impact

- Affected specs: fetch-popular-articles
- Affected code:
  - Modified:
    - src/github_profile/fetchers/popular.py
    - src/github_profile/fetchers/popular_articles.py
    - tests/test_popular_fetcher.py
    - tests/test_atom_fetcher.py
    - tests/test_popular_articles.py
    - tests/test_algolia_fetcher.py
  - New: none
  - Removed: none

