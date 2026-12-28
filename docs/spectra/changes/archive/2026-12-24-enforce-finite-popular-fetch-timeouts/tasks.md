## 1. Atom timeout 驗證

- [x] 1.1 實作「Validate timeout as positive and finite before network I/O」及「Validate popular article resolution timeout before requests」中的 Atom fetcher 契約：fetch_articles_by_paths 對 NaN、正負無限值、0、負值在任何 request 前拋出 ValueError，並保留有效有限 timeout 的既有行為；修改 src/github_profile/fetchers/atom.py 與 tests/test_atom_fetcher.py，驗證目標為 timeout 邊界測試及 request 未發出的斷言。

## 2. Algolia request timeout

- [x] 2.1 實作「Pass the validated timeout to every Algolia request」、「Keep Algolia transport and Atom client injection separate」及「Apply the validated timeout to every Algolia request」中的 Algolia 契約：每個 POST attempt 使用 search_algolia_records 收到的有限正值 timeout，並保留 AlgoliaConfigurationError、managed client、transport 注入及 retry 行為；修改 src/github_profile/fetchers/algolia.py 與 tests/test_algolia_fetcher.py，驗證目標為每次 request timeout（含重試）斷言及既有有效 timeout 測試。

## 3. Coordinator timeout 驗證

- [x] 3.1 [after: 1.1, 2.1] 實作「Validate timeout as positive and finite before network I/O」及「Validate popular article resolution timeout before requests」中的 coordinator 契約：fetch_popular_article_results 對 NaN、正負無限值、0、負值在呼叫 Atom 前拋出 ValueError，並將有效有限 timeout 原值傳給 Atom 與 Algolia；修改 src/github_profile/fetchers/popular_articles.py 與 tests/test_popular_articles.py，驗證目標為無下游呼叫邊界測試及有效 timeout forwarding 斷言。

## 4. 驗證證據同步

- [x] 4.1 將本次已觀察的測試套件結果與 scenario coverage 結果寫入本檔；完成條件為保留前三個已完成任務且紀錄命令與結果，驗證方式為檢視此檔及重新查詢 Spectra task status。
- [x] 4.2 將已觀察的測試與 scenario coverage 結果寫成可保留的表格並確認回讀內容；驗證方式為重新讀取本表且確認 4 個 scenario 均有測試。

## 5. 其餘公開 fetcher timeout 測試

- [x] 5.1 實作「Extend finite timeout validation to latest and Popular API fetchers」及「Reject non-finite latest Atom fetch timeout before requests」要求的回歸測試：`fetch_latest_articles()` 對 NaN、正負無限值、0、負值在 HTTP request 前拋出 `ValueError`；修改 `tests/test_atom_fetcher.py`，驗證目標為參數化無效 timeout 測試及 request 未發出的斷言。
- [x] 5.2 實作「Extend finite timeout validation to latest and Popular API fetchers」及「Reject non-finite Popular API timeout before requests」要求的回歸測試：`fetch_popular_articles()` 對 NaN、正負無限值、0、負值在 HTTP request 前拋出 `ValueError`；修改 `tests/test_popular_fetcher.py`，驗證目標為參數化無效 timeout 測試及 request 未發出的斷言。

## 驗證紀錄

