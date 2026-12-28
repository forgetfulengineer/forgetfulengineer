## Problem

熱門文章解析流程的 coordinator、Atom fetcher 與 Algolia fetcher，以及兩個公開文章 fetcher，必須對 timeout 使用一致的有限正值契約。原有 coordinator、Atom 與 Popular API fetcher 只檢查 timeout 是否大於 0，NaN 與正無限值會通過；Algolia 雖已驗證有限正值，request 仍須明確使用公開參數。

## Root Cause

`fetch_popular_article_results()`、`fetch_articles_by_paths()`、`fetch_latest_articles()` 與 `fetch_popular_articles()` 原本只檢查 `timeout <= 0`；`_search_batch()` 原本未在每次 `client.post()` 傳入 timeout。這些入口缺少一致的有限值驗證，而 Algolia request 層未明確套用參數。

## Proposed Solution

所有 timeout 入口拒絕 NaN、正負無限值、0 與負值，並在 request 前驗證；沿用各函式既有錯誤類型。Algolia 每次 request（包括重試）明確傳入已驗證的 timeout。保留 Atom client 與 Algolia transport 的分離，以及所有有效有限 timeout 呼叫的既有輸出與 retry 行為。

## Success Criteria

- `fetch_articles_by_paths()`、`fetch_latest_articles()`、`fetch_popular_articles()` 與 `fetch_popular_article_results()` 對 NaN、正負無限值、0、負值在 request 前引發 `ValueError`；對應 Atom、Popular API 與 coordinator 測試確認。
- `search_algolia_records()` 對相同無效值在 request 前引發 `AlgoliaConfigurationError`；Algolia 測試確認每次 POST retry 都傳入公開參數的有限正值。
- 有效有限 timeout 的既有結果、client 邊界與 retry 行為維持不變；相關 fetcher 測試通過。

## Impact

- Affected specs: `fetch-popular-articles`, `fetch-latest-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/atom.py`
  - Modified: `src/github_profile/fetchers/algolia.py`
  - Modified: `src/github_profile/fetchers/popular_articles.py`
  - Modified: `src/github_profile/fetchers/popular.py`
  - Modified: `tests/test_atom_fetcher.py`
  - Modified: `tests/test_algolia_fetcher.py`
  - Modified: `tests/test_popular_articles.py`
  - Modified: `tests/test_popular_fetcher.py`
