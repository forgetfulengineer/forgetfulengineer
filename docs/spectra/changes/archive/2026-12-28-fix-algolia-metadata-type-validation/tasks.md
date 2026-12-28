## 1. 修正與迴歸測試

- [x] 1.1 修正 src/github_profile/fetchers/algolia.py 的 Normalize Algolia metadata using the Article contract 行為，僅缺少 categories 或 tags 時使用空清單，已提供值交由 Article 驗證；於 tests/test_algolia_fetcher.py 新增合法清單與兩欄位各六種無效值的參數化測試，確認無效 hit 回傳 None 且有效 hit 可獨立解析。驗證測試內容涵蓋缺欄位、合法清單及指定無效值。

## 2. 驗證

- [x] 2.1 [after: 1.1] 執行 uv run pytest tests/test_algolia_fetcher.py 與 uv run ruff check src tests，確認兩者皆成功且熱門排名與批次處理未變更。
