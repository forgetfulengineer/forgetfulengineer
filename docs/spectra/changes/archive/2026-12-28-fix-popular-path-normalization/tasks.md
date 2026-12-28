## 1. 路徑正規化

- [x] 1.1 保留字面百分比的編碼，完成「Normalize and deduplicate article paths」與「保留字面百分比的編碼」決策。修改 src/github_profile/fetchers/popular.py、tests/test_popular_fetcher.py，加入 %25、%3F、%23、Unicode、%2520 冪等性與 %20 拒絕案例。驗證 uv run pytest tests/test_popular_fetcher.py。

## 2. 來源比對

- [x] 2.1 [after: 1.1] 驗證「Canonicalize Atom Feed paths and select newest duplicate」的雙重編碼匹配與最新重複項目規則；修改 tests/test_atom_fetcher.py，執行 uv run pytest tests/test_atom_fetcher.py。
- [x] 2.2 [after: 1.1] 依「分離比對鍵與輸出資料」修改 src/github_profile/fetchers/popular_articles.py，統一 Atom、missing 與 Algolia 的 canonical key，無效路徑不查詢並回傳 fallback。修改 tests/test_popular_articles.py，驗證 Atom 命中不查 Algolia、Algolia 補查、相同鍵的多筆輸入及原始 path、rank、順序；執行 uv run pytest tests/test_popular_articles.py。
- [x] 2.3 [after: 1.1] 依「保留既有來源優先規則」確認 Algolia operation 與 permalink 精確匹配使用共用正規化規則；修改 tests/test_algolia_fetcher.py 補原始及雙重編碼路徑案例，執行 uv run pytest tests/test_algolia_fetcher.py。

## 3. 整體檢查

- [x] 3.1 [after: 2.1, 2.2, 2.3] 確認四組 fetcher 回歸測試與程式格式通過。執行 uv run pytest tests/test_popular_fetcher.py tests/test_atom_fetcher.py tests/test_popular_articles.py tests/test_algolia_fetcher.py、uv run ruff check src tests、uv run ruff format --check src tests。

