## Context

`src/github_profile/fetchers/atom.py` 透過 `httpx.Client` 取得 Atom XML 位元組（`response.content`），並以 `_build_feed_response_headers` 建構小寫鍵字典傳入 `feedparser.parse`。先前變更 `fix-atom-feed-fetching` 決策「2. 傳入 `response.content` 與正規化後的 `response_headers` 給 `feedparser.parse`」確立了：若原回應含 `content-type` 則保留，並一律設定絕對 `content-location` 以供相對 `<link>` 解析。

然而實測 `feedparser` 6.0.14 的 `convert_to_utf8` 發現，當 `response_headers` 非空（包含 `content-location`）卻缺少 `content-type` 鍵時，`feedparser` 會將預設編碼設為 `xml_encoding or 'iso-8859-1'` 並標記 `NonXMLContentType('no Content-type specified')`。若 Atom XML 未包含 `<?xml ... encoding="..."?>` 宣告，UTF-8 中文位元組會被 `iso-8859-1` 無錯誤地誤解碼為亂碼（mojibake）。

## Goals / Non-Goals

**Goals:**
- 當 HTTP 回應缺少或為空的 `Content-Type` 且 Atom XML 未帶 `<?xml ...?>` 編碼宣告時，確保 `feedparser` 預設以 `utf-8` 正確解碼中文內容。
- 維持無 HTTP charset 時對 `<?xml ... encoding="..."?>` 編碼宣告（如 `iso-8859-1`）的既有支援。
- 維持透過 `content-location` 解析相對 `<link>` 基底 URI 的既有行為。

**Non-Goals:**
- 不變更 `Article` Pydantic 模型欄位、封面檢查邏輯、分類／標籤解析邏輯或排序去重規則。
- 不改為自行以 `response.text` 或自製 regex 偵測 XML 編碼後傳入字串給 `feedparser.parse`（維持 `fix-atom-feed-fetching` 決策 2 之原則）。
- 不新增外部相依套件（如 `chardet` / `charset-normalizer`）。

## Decisions

### 1. 缺少 Content-Type 時補上無 charset 的 application/xml 預設標頭

- **選擇**：在 `_build_feed_response_headers(response)` 中，當 `response.headers.get("content-type")` 缺失或僅含空白／空字串時，設定 `headers["content-type"] = "application/xml"`（刻意不附帶 `; charset=...`）；若原回應已提供非空 `Content-Type`，則維持原值不變。
- **理由**：
  1. 延續 `fix-atom-feed-fetching` 決策「2. 傳入 `response.content` 與正規化後的 `response_headers` 給 `feedparser.parse`」，將編碼偵測與 RFC 3986 相對 URI 解析完全委由 `feedparser` 處理，僅補齊原決策未涵蓋的缺省標頭邊界。
  2. 依據 `feedparser.encodings.convert_to_utf8`，`application/xml`（無 `charset`）使 `http_encoding` 為空字串，因此計算式 `rfc3023_encoding = http_encoding or xml_encoding or 'utf-8'` 會先尊重 XML 宣告編碼，無宣告時才落回 `'utf-8'`，同時消除假性 `NonXMLContentType` bozo 錯誤。
  3. 選用通用 `"application/xml"` 而非 `"application/atom+xml"`，可同時相容潛在的非 Atom XML（如 `feedparser` 仍可解析並辨識的 RSS 2.0 XML），兩者在 `convert_to_utf8` 中走完全相同的邏輯分支。
- **替代方案**：
  - 改為在呼叫端先將 `response.content` 自行解碼成 `str` 再傳給 `feedparser.parse`（已拒絕：會重新引入 `feedparser` 將非 `<` 開頭字串誤判為檔案路徑或 URL 的問題，且須重複實作 BOM 與 XML 宣告解析）。
  - 改為不傳 `response_headers` 並自行對每個 `entry.link` 執行 `urljoin`（已拒絕：重複實作 `feedparser` 內建的 RFC 3986 `xml:base` 與相對 URI 解析）。

## Implementation Contract

- **In Scope**:
  - `src/github_profile/fetchers/atom.py` 中的 `_build_feed_response_headers(response)`。
  - `tests/test_atom_fetcher.py` 中針對無 `Content-Type` 與 UTF-8／XML 編碼／相對連結的測試覆蓋。
- **Out of Scope**:
  - `src/github_profile/models/article.py`、其他 fetcher、storage、generator、CLI 與 CI workflow。
- **Observable Behavior & Invariants**:
  - 當 `response.headers.get("content-type")` 存在且去除前後空白後非空時，`_build_feed_response_headers` 回傳字典的 `"content-type"` 鍵值須與原標頭（去除前後空白或原樣）一致。
  - 當 `response.headers.get("content-type")` 缺失或去除前後空白後為空時，`_build_feed_response_headers` 回傳字典的 `"content-type"` 鍵須為 `"application/xml"`（不含 `charset` 參數）。
  - `_build_feed_response_headers` 仍須一律產生絕對 URI 的 `"content-location"` 鍵。
  - 透過 `_fetch_and_build_articles`／`fetch_latest_articles` 解析「無 `Content-Type` 標頭且無 `<?xml ...?>` 宣告的 UTF-8 中文 Atom Feed」時，回傳的 `Article` 欄位（`title`、`categories`、`tags`）須正確保留中文無亂碼。
  - 透過 `_fetch_and_build_articles` 解析「無 `Content-Type` 標頭但帶有 `<?xml version="1.0" encoding="iso-8859-1"?>` 宣告的非 UTF-8 Atom Feed」時，仍須依 XML 宣告正確解碼。
  - 當伺服器無 `Content-Type` 且回傳非 XML 純文字（如 `"not xml"`）時，`_fetch_and_build_articles` 仍須因 `parsed.bozo` 或缺少 `version` 且無有效 entries 而拋出 `FeedParseError`。
- **Acceptance Criteria**:
  - `uv run pytest tests/test_atom_fetcher.py` 全數通過（包含新增之無 `Content-Type` 無 XML 宣告 UTF-8 中文測試）。
  - `uv run ruff check src tests` 通過。

## Risks / Trade-offs

- [無 `Content-Type` 的非 XML 純文字回應不再觸發 `NonXMLContentType`] → 仍會因 SAX 解析失敗導致 `parsed.bozo` 為真且 `parsed.get("version")` 為空，`_fetch_and_build_articles` 依然會拋出 `FeedParseError`，不影響錯誤處理契約。
- [伺服器刻意不送 `Content-Type` 且實際傳送未宣告編碼的 `iso-8859-1` 位元組] → `feedparser` 會先嘗試 `utf-8` 並於 `UnicodeDecodeError` 時自動 fallback 至 `windows-1252`／`iso-8859-2`（或標記編碼錯誤），實務上現代 Atom Feed 未宣告編碼時幾近全為 UTF-8，利大於弊。

## Migration Plan

純函式內部行為修正，無資料結構變更或儲存遷移需求，隨程式碼部署直接生效。

## Open Questions

無。
