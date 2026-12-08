## Context

`src/github_profile/fetchers/atom.py` 中的 `_fetch_and_build_articles` 負責透過 `httpx.Client` 擷取 Atom Feed、以 `feedparser` 解析並轉為已驗證的 `Article` 列表。現有實作已對封面圖片檢查（`_check_cover_status`）啟用 `follow_redirects=True`，且在先前的 `fetch-latest-articles` 變更中已確立「可注入 `httpx.Client` 與明確錯誤傳遞策略」（第 4 項決策：Feed 層級失敗一律拋出明確例外，避免下游誤判為空列表）。然而 `_fetch_and_build_articles` 在請求呼叫、解析輸入、基底 URI 傳遞與 `FeedParseError` 檢查順序上仍有四處缺口。

## Goals / Non-Goals

**Goals:**
- 確保 `client.get` 在內部建立或外部注入 `httpx.Client` 時皆能一致跟隨 HTTP `3xx` 轉址。
- 傳遞原始位元組 `response.content` 給 `feedparser.parse`，消除非 XML 字串被誤判為檔案路徑／URL 的風險，並讓 XML 宣告編碼生效。
- 透過 `response_headers` 提供絕對 `content-location`，使缺乏 `xml:base` 的相對 `<link>` 能正確展開為絕對網址。
- 將 `FeedParseError` 檢查移至 `_parse_entry` 驗證迴圈之後，確保 `bozo` 或缺少 `version` 且無任何有效 `Article` 時一定拋出 `FeedParseError`。

**Non-Goals:**
- 不修改 `Article` Pydantic 模型欄位或封面圖片檢查邏輯（`_resolve_cover_url` / `_check_cover_status`）。
- 不變更 `fetch_latest_articles` 的公開函式簽章、預設參數或既有回傳排序／去重／限量語意。
- 不實作 JSON 寫入、README 渲染或 Popular API fetcher。

## Decisions

### 1. 在 `client.get` 呼叫點明確傳入 `follow_redirects=True`
- **選擇**：在 `_fetch_and_build_articles` 呼叫 `client.get(feed_url, follow_redirects=True)`，而非僅在 `fetch_latest_articles` 建立 `managed_client` 時設定。
- **理由**：外部（包含測試 `MockTransport` 與未來 Pipeline）注入的 `httpx.Client` 預設 `follow_redirects=False`；於呼叫點設定可確保所有呼叫路徑行為一致，且與 `_check_cover_status` 的既有寫法對齊。

### 2. 傳入 `response.content` 與正規化後的 `response_headers` 給 `feedparser.parse`
- **選擇**：以 `feedparser.parse(response.content, response_headers=headers)` 取代 `feedparser.parse(response.text)`。`headers` 以小寫鍵構成：若原回應含 `content-type` 則保留；`content-location` 則於原標頭存在時以 `urllib.parse.urljoin(str(response.url), raw_cl)` 解析為絕對 URI，否則直接使用轉址後的最終 `str(response.url)`。
- **理由**：`feedparser` 對 `bytes` 僅進行串流／內容解析，不會將非 `<` 開頭的文本當成本機檔案或外部 URL 請求，同時能正確讀取 XML 宣告的 `encoding`；保留 `content-type` 並提供絕對 `content-location` 則兼顧 HTTP charset 提示與無 `xml:base` 之相對 `<link>` 解析。
- **替代方案**：僅在解析前手動檢查字串是否以 `<` 開頭並自行用 `urljoin` 修正 `entry.link`（已拒絕，因無法修正 `response.text` 提前錯誤解碼的問題，且重複實作 `feedparser` 內建的 RFC 3986 相對 URI 解析能力）。

### 3. 先執行 `_parse_entry` 過濾再判定 `FeedParseError`
- **選擇**：先走訪 `parsed.entries` 並以 `_parse_entry` 收集有效的 `_ParsedEntry` 列表 `entries`，再檢查 `if (parsed.bozo or not parsed.get("version")) and not entries: raise FeedParseError(...)`。
- **理由**：延續 `fetch-latest-articles` 第 4 項決策（不將解析失敗誤判為合法空 Feed），同時保留既有對「輕微 `bozo` 警告但仍產出有效文章」的容錯，以及「合法空 Feed（`not parsed.bozo` 且具備 `version`）回傳 `[]`」的語意。

## Implementation Contract

- **Behavior**: 呼叫 `fetch_latest_articles` 取得 Atom Feed 時，自動跟隨 `3xx` 轉址；以原始位元組與最終絕對 `content-location` 解析 XML 編碼與相對 `<link>`；當 `feedparser` 回報 `bozo` 或缺少 `version` 且過濾後無任何有效 `_ParsedEntry` 時拋出 `FeedParseError`。
- **Interface / data shape**: `fetch_latest_articles(feed_url: str = DEFAULT_ATOM_FEED_URL, *, client: httpx.Client | None = None, limit: int = 5, timeout: float = 10.0) -> list[Article]` 簽章不變；內部僅調整 `_fetch_and_build_articles`（位於 `src/github_profile/fetchers/atom.py`）的實作。
- **Failure modes**:
  - HTTP 4xx/5xx（轉址後最終回應）→ 拋出 `httpx.HTTPStatusError`。
  - 逾時或傳輸錯誤 → 拋出 `httpx.RequestError`。
  - 非 XML／格式損壞／無 `version` 且無有效文章（含僅剩殘缺 entry）→ 拋出 `FeedParseError`。
  - 合法 Atom Feed 且無文章或所有合法格式之 entry 因缺少必要欄位被 `_parse_entry` 排除（`not parsed.bozo` 且有 `version`）→ 回傳 `[]`。
- **Acceptance criteria**:
  - `uv run pytest tests/test_atom_fetcher.py` 全數通過，包含新增的 3xx 轉址、非 `<` 開頭文本、`iso-8859-1`／非 UTF-8 XML 宣告解碼、相對 `<link>` 解析、`bozo` 伴隨殘缺 entry 拋出 `FeedParseError`、合法空 Feed 回傳 `[]` 之測試。
  - `uv run pytest`、`uv run ruff check .` 與 `uv run ruff format --check .` 無錯誤。
- **Scope boundaries**:
  - In scope: `src/github_profile/fetchers/atom.py` 中 `_fetch_and_build_articles` 的請求／解析／錯誤判定邏輯，以及 `tests/test_atom_fetcher.py` 的單元測試。
  - Out of scope: `Article` 模型、`tests/test_article_model.py`、封面驗證邏輯、下游儲存或 README 生成。

## Risks / Trade-offs

- [部分伺服器回傳錯誤的 `Content-Type` charset 與 XML 宣告衝突] → 保留 `content-type` 交由 `feedparser` 依標準優先序與 `bozo` 容錯處理；只要仍能產出有效 `_ParsedEntry` 即不中斷流程。
- [測試環境中 `MockTransport` 回傳 `httpx.Response` 時 `response.url` 依賴請求 URL] → `httpx.MockTransport` 會自動將 `request.url`（含模擬轉址後的目標 URL）綁定至 `response.url`，可直接覆蓋最終 `content-location` 行為。
