## Problem

Algolia 遇到短暫的遠端連線中斷時，可能直接把 HTTPX 原始例外漏給呼叫端；若 Retry-After 是 NaN 或 Infinity，也可能無法使用既有指數退避。批次查詢因此無法一致地恢復或回報整合錯誤。

## Root Cause

_search_batch() 目前只重試 timeout 與 network errors，未涵蓋 httpx.RemoteProtocolError。_retry_after_seconds() 解析浮點值後未檢查有限性，非有限值可能被當成有效 delay 回傳。

## Proposed Solution

讓非有限或無效的 Retry-After 回傳 None，由既有指數退避處理。只將遠端 httpx.RemoteProtocolError 加入暫時性重試，沿用 MAX_ATTEMPTS；重試耗盡時一律由 AlgoliaIntegrationError 對外回報。保留有限 Retry-After、429／5xx、其他非暫時性 HTTP status 的既有行為。

## Success Criteria

- tests/test_algolia_fetcher.py 證明 NaN 與 Infinity 使用指數退避，有限 Retry-After 仍採用指定 delay。
- tests/test_algolia_fetcher.py 證明 httpx.RemoteProtocolError 可在上限內重試成功，耗盡後拋出 AlgoliaIntegrationError；client 端 httpx.LocalProtocolError 不重試。
- uv run pytest tests/test_algolia_fetcher.py 通過，且兩個修改檔的 Ruff lint 與 format check 通過。

## Impact

- Affected specs: fetch-popular-articles
- Affected code:
  - Modified: src/github_profile/fetchers/algolia.py
  - Modified: tests/test_algolia_fetcher.py
