## Context

`fetch_popular_articles` 遇到無效 JSON 與非 200 HTTP 回應時會拋出 `PopularApiError`。目前無效 JSON 的錯誤訊息包含完整設定 URL；非 200 回應中的 API 錯誤欄位只經過去除首尾空白，未跳脫欄位內的換行或其他控制字元。現有能力 `fetch-popular-articles` 已定義 HTTP 抓取與錯誤傳遞行為，本次只補上錯誤訊息的安全呈現契約。

## Goals / Non-Goals

**Goals:**

- 無效 JSON 錯誤訊息不得暴露 URL userinfo、query 憑證或 fragment。
- 非 200 的 API `code` 與 `message` 欄位須跳脫換行及其他控制字元。
- 維持 `PopularApiError` 類型、HTTP 狀態資訊與成功回應行為。

**Non-Goals:**

- 不處理其他 fetcher 的 URL 或錯誤訊息，也不新增全專案通用的遮罩工具。
- 不改變 HTTP 請求、重新導向、回應解析或網路例外傳遞行為。

## Decisions

### 無效 JSON 錯誤只顯示遮罩後的 URL

顯示 URL 由解析後的 scheme、hostname（含 port）與 path 組成，省略 userinfo、query 與 fragment。若解析或 authority 重建失敗，使用固定遮罩字串，不得回退顯示原始 URL。保留端點路徑可協助呼叫端辨識請求目標；IPv6 hostname 重建時須保留方括號。

替代方案是完全不在錯誤訊息顯示 URL。這能進一步減少資訊，但也會失去端點辨識資訊；遮罩 URL 保留了需求指定的 scheme、host、port 與 path。

### 非 200 API 欄位以 repr 格式呈現

非空的 `code` 與 `message` 使用 `!r` 格式化，與 HTTP 200 業務錯誤的既有呈現方式一致。Python 字串表示法會跳脫內嵌換行與控制字元，同時保留診斷內容。

替代方案是直接移除控制字元；採用跳脫可保留遠端欄位資訊，也能與既有業務錯誤訊息格式一致。

## Implementation Contract

`fetch_popular_articles` 遇到無效 JSON 或非 200 回應時仍須拋出 `PopularApiError`。無效 JSON 的錯誤訊息只可顯示 URL 的 scheme、hostname（含 port）與 path，且必須省略 userinfo、query 及 fragment。若 URL 無法安全解析供錯誤訊息使用，必須顯示固定遮罩字串，不得輸出原始 URL。非 200 JSON 錯誤回應中，非空字串 `code` 與 `message` 必須以 `!r` 呈現，讓內嵌換行與 carriage return 不會成為錯誤訊息中的原始控制字元；缺漏或非字串選填欄位仍予以省略。本次範圍限於 `src/github_profile/fetchers/popular.py` 與 `tests/test_popular_fetcher.py`，不改變 `PopularApiError` 類型或請求行為。

驗收方式：以 `https://user:secret@example.com/api?token=abc` 搭配無效 JSON 回應執行測試，並以含 `\n`、`\r` 的非 200 欄位執行測試；接著執行 `uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest`。

## Risks / Trade-offs

- **風險：** URL authority 重建可能錯誤處理 IPv6 或無效 port。→ **緩解方式：** 保留 IPv6 方括號；解析或讀取 port 遇到 `ValueError` 時使用固定遮罩字串。
- **取捨：** `!r` 會在欄位值周圍加上引號。此格式與 HTTP 200 業務錯誤一致，且能以跳脫字元明確呈現控制字元。
