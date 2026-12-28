## 1. Algolia 重試修正

- [x] 1.1 實作「將遠端 protocol disconnect 加入既有有界重試」與「以有限性檢查拒絕不可用的 Retry-After delay」，並完成 Classify Algolia transport and response failures：非有限或無效 Retry-After 使用既有指數退避，僅 RemoteProtocolError 加入三次總嘗試並在耗盡時包裝為 AlgoliaIntegrationError，LocalProtocolError 維持單次失敗；在 tests/test_algolia_fetcher.py 加入 NaN／Infinity fallback、遠端錯誤重試成功與耗盡、client 錯誤不重試的回歸測試。驗證：uv run pytest tests/test_algolia_fetcher.py，以及對 src/github_profile/fetchers/algolia.py 和 tests/test_algolia_fetcher.py 執行 Ruff lint 與 format check。
