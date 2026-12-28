## 1. 隔離 Algolia request client 設定

- [x] 1.1 完成「Search Algolia with bounded Multi-Queries batches」及「Algolia transport 與 Atom client 分開注入」：將 Algolia HTTP request 與 Atom 呼叫端 client 隔離，保留獨立 transport 測試注入；驗證 `tests/test_algolia_fetcher.py` 的 auth/敏感預設 headers 案例確認 Algolia 不會收到這些值，並以 `tests/test_popular_articles.py` 確認 Atom 仍使用呼叫端 client。

## 2. 限制 Algolia permalink origin

- [x] 2.1 [after: 1.1] 完成「Accept only a unique exact Algolia record match」及「驗證 permalink 完整 origin 後再比對 path」：先驗證 HTTPS origin、userinfo 與 URL 格式，再套用既有 slug/path/唯一命中規則；驗證 `tests/test_algolia_fetcher.py` 的正確 origin、異 host、HTTP、userinfo、非預期 port、malformed URL 案例皆符合 spec，並以 `tests/test_popular_articles.py` 確認未命中仍維持 fallback。

