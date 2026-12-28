## Context

`src/github_profile/fetchers/atom.py` 目前提供兩個公開抓取函式：`fetch_latest_articles()`（委派 `_fetch_and_build_articles()`）與 `fetch_articles_by_paths()`（委派 `_fetch_articles_by_paths()`，由 `src/github_profile/fetchers/popular_articles.py` 呼叫）。兩個內部函式目前各自重複執行 HTTP `GET`、`feedparser.parse()`、`has_parse_error` 判定與 `FeedParseError` 組裝，且存在兩個一致性的缺陷：

1. 當 `parsed.bozo` 為真（非 `NonXMLContentType`）或缺少 `version` 時，只要 parser 仍回傳 entries，就不會拋出 `FeedParseError`，導致不完整或截斷的 Feed 被視為完整結果。
2. `FeedParseError` 例外訊息直接插入未遮罩的 `feed_url`，可能暴露 userinfo（帳密）或敏感 query parameters。

`src/github_profile/fetchers/popular.py` 已有 `_sanitize_url_for_error(url: str) -> str`，`atom.py` 目前也已從該模組匯入 `normalize_popular_path`，可直接重用既有遮罩函式而不需新增模組。

## Goals / Non-Goals

**Goals:**

- 統一 `_fetch_and_build_articles()` 與 `_fetch_articles_by_paths()` 的 Atom Feed 抓取、解析、完整性檢查與錯誤 URL 遮罩邏輯。
- 對所有非 `NonXMLContentType` 的 parse error 或缺少 `version` 的回應，即使 `parsed.entries` 非空，也立即拋出 `FeedParseError`。
- 保留現行明確處理的 `NonXMLContentType` 特例（`NonXMLContentType` 且具備 `version` 時不視為 parse error）。
- 在 `FeedParseError` 訊息中重用 `_sanitize_url_for_error()` 遮罩 `feed_url`，只保留安全的 scheme、host、port 與 path，解析失敗或缺少 scheme/hostname 時使用 `<redacted URL>`。
- 同步更新 `fetch-latest-articles` 與 `fetch-popular-articles` 兩份有效規格。

**Non-Goals:**

- 不修改已封存的變更文件（封存文件維持歷史紀錄）。
- 不變更 `_parse_entry()`、Pydantic `Article` model 驗證規則，或合法 Feed 內個別無效 entry 被略過的行為。
- 不變更 `popular_articles.py` 的 Algolia fallback 流程與 `PopularArticleResult` 資料結構。
- 不修改 `popular.py` 中 `_sanitize_url_for_error()` 的既有行為與簽名。

## Decisions

### 1. 抽出 `_fetch_parsed_feed()` 共用並嚴格拒絕不完整 Feed

**Supersedes**: fix-atom-feed-fetching / 3. 先執行 `_parse_entry` 過濾再判定 `FeedParseError`

- **選擇**：在 `src/github_profile/fetchers/atom.py` 新增私有函式 `_fetch_parsed_feed(feed_url: str, *, client: httpx.Client) -> feedparser.FeedParserDict`，依序執行 HTTP `GET`（`follow_redirects=True`）、`response.raise_for_status()`、`feedparser.parse(response.content, response_headers=_build_feed_response_headers(response))`，並立即檢查 `has_parse_error = (parsed.bozo and not is_non_xml_content_type) or not parsed.get("version")`。只要 `has_parse_error` 為真，立即拋出 `FeedParseError`，不再檢查 `entries` 或 `parsed.entries` 是否為空。`_fetch_and_build_articles()` 與 `_fetch_articles_by_paths()` 皆呼叫 `_fetch_parsed_feed()`。
- **理由**：
  1. 兩個函式需要相同的 Feed 完整性契約：截斷或損毀的 Feed 無論對「最新 5 篇」或「熱門路徑配對」都不應被視為完整結果，否則會導致錯誤的最新文章清單或不必要的 Algolia fallback。
  2. 先行判定 parse error 可避免對損毀 Feed 執行多餘的 `_parse_entry()` 驗證與 warning 日誌。
  3. 保留 `is_non_xml_content_type = isinstance(parsed.get("bozo_exception"), feedparser.NonXMLContentType)`，確保伺服器誤標 `Content-Type` 但實際回傳合法 Atom/RSS（具備 `version`）的特例仍可正常解析；若為 `NonXMLContentType` 且缺乏 `version`（如 HTML/純文字），仍會拋出 `FeedParseError`。
  4. 先前 `fix-atom-feed-fetching` 決策 3 假設輕微 `bozo` 警告可容錯放行，但在熱門文章整合加入後，此行為使不完整 Feed 被誤判為 Atom miss；已確認推翻該決策並改採兩邊一致的 fail-closed 行為。
- **替代方案**：
  - 只修改 `_fetch_articles_by_paths()` 而保留 `_fetch_and_build_articles()` 的 `and not entries`（已拒絕：兩個處理相同來源的函式會出現不一致語意，且截斷 Feed 仍可能被 `fetch_latest_articles()` 誤判為完整最新文章）。

### 2. 重用 `_sanitize_url_for_error()` 遮罩 `FeedParseError` 中的 `feed_url`

- **選擇**：在 `src/github_profile/fetchers/atom.py` 從 `github_profile.fetchers.popular` 匯入既有 `_sanitize_url_for_error()`，並在 `_fetch_parsed_feed()` 建構 `FeedParseError` 時使用 `safe_url = _sanitize_url_for_error(feed_url)`。
- **理由**：`_sanitize_url_for_error()` 已實作並通過測試（保留 scheme、hostname（含 IPv6 括號）、port 與 path；移除 userinfo、query 與 fragment；解析失敗或缺少 scheme/hostname 時回傳 `<redacted URL>`），且 `atom.py` 已依賴 `popular.py` 的 `normalize_popular_path`，直接重用可確保跨 fetcher 錯誤訊息遮罩規則一致。
- **替代方案**：
  - 在 `atom.py` 另寫一份 URL 遮罩函式（已拒絕：重複實作既有邏輯，增加日後規則分歧風險）。

## Implementation Contract

- **Behavior**：
  - `fetch_latest_articles()` 與 `fetch_articles_by_paths()` 在取得回應後皆透過 `_fetch_parsed_feed()` 驗證 Feed 完整性。
  - 當 `parsed.bozo` 為真且 `parsed.get("bozo_exception")` 不是 `feedparser.NonXMLContentType`，或 `parsed.get("version")` 為假值時，即使 `parsed.entries` 非空，也必須拋出 `FeedParseError`。
  - 當 `parsed.get("bozo_exception")` 為 `feedparser.NonXMLContentType` 且 `parsed.get("version")` 為真值時，允許繼續解析 entries。
  - 合法且無 parse error 的 Feed 若包含個別無效 entry（如缺 `published` 或無效 URL），仍由 `_parse_entry()` 略過而不拋出 `FeedParseError`；合法空 Feed 仍回傳 `[]`。
  - `FeedParseError` 訊息不得包含 `feed_url` 的 userinfo、query 或 fragment；僅保留安全的 scheme、host（含 IPv6 括號）、port 與 path；無法安全解析的 URL 以固定文字 `<redacted URL>` 代替。
- **Interface / Data Shape**：
  - 公開函式簽名 `fetch_latest_articles(...)`、`fetch_articles_by_paths(...)`、`fetch_popular_article_results(...)` 與 `FeedParseError` 型別均維持不變。
  - 新增模組內部函式 `_fetch_parsed_feed(feed_url: str, *, client: httpx.Client) -> feedparser.FeedParserDict`。
  - 重用 `github_profile.fetchers.popular._sanitize_url_for_error(url: str) -> str`。
- **Failure Modes**：
  - HTTP 非 2xx 狀態維持 `httpx.HTTPStatusError`；逾時／連線失敗維持 `httpx.RequestError`。
  - `fetch_articles_by_paths()` 遇到不完整 Feed 時直接拋出 `FeedParseError`，由 `fetch_popular_article_results()` 向上傳遞，不得將未出現的熱門路徑送往 Algolia fallback。
- **Acceptance Criteria**：
  - `tests/test_atom_fetcher.py` 同時覆蓋 `fetch_latest_articles()` 與 `fetch_articles_by_paths()` 在下列情境的行為：`bozo=True` 且有 entries、無 entries 的 parse error、含帳密與敏感 query/fragment 的 URL 遮罩、malformed URL 顯示 `<redacted URL>`、合法 Feed 與 `NonXMLContentType`（含 valid `version`）特例正常通過。
  - 執行 `pytest` 與 `ruff check` 全數通過。
- **Scope Boundaries**：
  - In scope：`src/github_profile/fetchers/atom.py`、`tests/test_atom_fetcher.py`、以及對應的 `fetch-latest-articles` 與 `fetch-popular-articles` 規格 delta。
  - Out of scope：已封存變更文件、`_parse_entry()` / `Article` 驗證邏輯、`popular_articles.py` 的 Algolia fallback 流程、`_sanitize_url_for_error()` 實作本身。

## Risks / Trade-offs

- [線上 Feed 若出現非致命 `bozo` 警告（例如 `CharacterEncodingOverride`），現在會拋出 `FeedParseError` 而非回傳部分文章] → 這是刻意的 fail-closed 設計，避免截斷或不完整 Feed 被下游誤當成完整資料；既有 `tests/fixtures/atom_sample.xml` 已實測為 `bozo=False`、`version='atom10'`，且 `NonXMLContentType`（具備 `version`）特例仍保留。
- [既有 `fetch-latest-articles` 決策 3 被推翻] → 已於本文件明確標註 `Supersedes`，並同步更新兩份有效規格。
