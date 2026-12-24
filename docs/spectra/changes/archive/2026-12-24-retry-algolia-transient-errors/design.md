## Context

封存的 algolia-api-integration 變更已建立 Algolia 查詢、最多三次總嘗試、429 的 Retry-After 支援與整合錯誤邊界。現行實作仍會把非有限 Retry-After 當成 delay，且遠端 protocol disconnect 未進入重試。這是既有 Algolia fetcher 的局部修正，不增加新模組或依賴。

## Goals / Non-Goals

**Goals:**

- 無效或非有限 Retry-After 使用既有指數退避。
- 遠端 httpx.RemoteProtocolError 使用既有三次總嘗試上限，耗盡後回報 AlgoliaIntegrationError。
- 維持 HTTP 429／5xx、有限 Retry-After 與非暫時性 HTTP status 的現有行為。

**Non-Goals:**

- 不重試 client 端 httpx.LocalProtocolError 或其他非暫時性錯誤。
- 不調整重試次數、退避公式、HTTP status 分類、timeout、其他 fetcher 或外部服務設定。
- 不新增依賴、重試抽象或 live API 驗證。

## Decisions

### 將遠端 protocol disconnect 加入既有有界重試

**Supersedes**: algolia-api-integration / 沿用 HTTPX 與 Pydantic，不增加整合依賴

既有決策以 connection／timeout、429、5xx 為重試範圍；本變更明確擴充為也重試遠端 httpx.RemoteProtocolError。沿用現有 request loop 與 MAX_ATTEMPTS，不增加另一層 retry。只捕捉 RemoteProtocolError，避免將 LocalProtocolError 等 client 端錯誤一併視為暫時性；重試耗盡沿用 AlgoliaIntegrationError。

### 以有限性檢查拒絕不可用的 Retry-After delay

解析成 float 後用 math.isfinite() 檢查；非有限值回傳 None，讓呼叫端使用既有 exponential fallback。有限值仍保留既有非負 delay 行為，HTTP-date 解析流程不變。直接 sleep 非有限值或新增自訂 delay 上限都會改變既有語意，且不是此修正所需。

## Implementation Contract

- 行為：HTTP 429 的有限 Retry-After 仍指定下一次等待時間；NaN、正負 Infinity 與無法解析值走既有指數退避。429／5xx 與 connection／timeout 的總嘗試上限仍為三次。
- 行為：遠端 httpx.RemoteProtocolError 可重試，最多三次總請求；第三次仍失敗時呼叫端收到 AlgoliaIntegrationError，且原始 HTTPX 例外保留為 cause。httpx.LocalProtocolError 不重試並維持原始 client error。
- 範圍：只調整 Algolia retry 實作與 tests/test_algolia_fetcher.py；不變更其他 fetcher 或 API。
- 驗收：新增回歸案例涵蓋 NaN／Infinity fallback、protocol error 重試成功與耗盡、LocalProtocolError 單次失敗；既有有限 Retry-After 與 HTTP 401／403 測試持續通過。執行 uv run pytest tests/test_algolia_fetcher.py，並對兩個修改檔執行 Ruff lint 與 format check。

## Risks / Trade-offs

- [重試遠端 protocol disconnect 會增加最多兩次請求] → 使用既有三次總嘗試上限與退避，不增加額外重試預算。
- [測試若真的 sleep 會變慢] → 透過 monkeypatch time.sleep 驗證 delay，不等待實際時間。
