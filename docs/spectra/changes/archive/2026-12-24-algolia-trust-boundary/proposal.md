## Problem

熱門文章的 metadata 會先由 Atom Feed 查找，未命中才查 Algolia。呼叫端注入的 HTTPX client 目前同時用於 Atom 與 Algolia；若 client 帶有全域 auth 或預設敏感 headers，這些值可能被送到 Algolia host。此外，Algolia hit 的 permalink 只按 path 比對，外站 URL 若 path 相同仍可能被建立成 Article.url。

## Root Cause

`fetch_popular_article_results()` 將同一個 client 傳給 Atom 與 Algolia。Algolia 請求透過該 client 的 `post()` 發出，因此套用 client 層 auth 與預設 headers。 `resolve_algolia_record()` 只正規化並比對 permalink path，沒有先要求 HTTPS、預期網站 origin、標準 port 或無 userinfo。

## Proposed Solution

隔離 Algolia request 的 HTTPX client 層 auth 與預設 headers，同時保留測試可替換底層 transport 的能力，且不改變 Atom fetcher 收到的 client 行為。解析 Algolia permalink 時，先要求其為無 userinfo 的 HTTPS URL，origin 與預期網站 origin 完全相同（scheme、host、port），再套用既有 slug 與 path exact-match 規則。無效 URL 或不符合 origin 的 hit 視為不匹配，保留既有 unresolved/fallback 行為。

## Non-Goals

不調整 Atom 優先順序、熱門文章順序或 rank；不改變 fallback 語義；不更改 Algolia index、查詢與 retry 策略；不擴大 cover URL 的驗證範圍。

## Success Criteria

- 在 `tests/test_algolia_fetcher.py` 驗證使用帶有 Basic 或 Bearer auth 及敏感預設 headers 的注入 client 時，Algolia 請求不含這些值，且可透過替換 transport 驗證 request。
- 在 `tests/test_algolia_fetcher.py` 驗證正確 HTTPS origin 與完全相符 path 的 permalink 會建立 Article。
- 在 `tests/test_algolia_fetcher.py` 驗證相同 path 的外站 host、HTTP scheme、userinfo、非預期 port 與 malformed URL 都回傳 unresolved（不建立 Article）。
- 在 `tests/test_popular_articles.py` 驗證 Atom 仍使用呼叫端注入的 client，且 Atom 命中優先與熱門 rank 保序不變。

## Impact

- Affected specs: fetch-popular-articles
- Affected code:
  - Modified: src/github_profile/fetchers/popular_articles.py
  - Modified: src/github_profile/fetchers/algolia.py
  - Modified: tests/test_popular_articles.py
  - Modified: tests/test_algolia_fetcher.py

