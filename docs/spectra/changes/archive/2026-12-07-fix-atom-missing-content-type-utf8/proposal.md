## Problem

當伺服器回應 Atom Feed（`200 OK`）時若未提供 HTTP `Content-Type` 標頭，且 XML 文件開頭未包含 `<?xml ...?>` 編碼宣告（例如直接以 `<feed xmlns="http://www.w3.org/2005/Atom">` 開頭），`fetch_latest_articles` 解析出的 UTF-8 中文內容（如文章標題或分類）會出現亂碼（mojibake），且 `feedparser` 會標記 `NonXMLContentType('no Content-type specified')`。

重現條件：
1. HTTP client 回傳 `200 OK`，`headers` 不含 `Content-Type`。
2. 回應主體為未帶 `<?xml ...?>` 宣告的 UTF-8 Atom XML 位元組，內含中文字符。
3. 呼叫 `fetch_latest_articles` 後，取得的 `Article.title` 或分類字串為 `iso-8859-1` 誤解碼後的亂碼。

## Root Cause

`_build_feed_response_headers` 在原回應缺少 `Content-Type` 時，仍會回傳包含 `content-location` 鍵的非空字典給 `feedparser.parse`。`feedparser.encodings.convert_to_utf8` 偵測到 `response_headers` 非空且不含 `content-type` 鍵時，會進入 `elif http_headers and 'content-type' not in http_headers:` 分支，標記 `NonXMLContentType('no Content-type specified')`，並將編碼預設為 `xml_encoding or 'iso-8859-1'`。當 XML 未帶 `<?xml ... encoding="..."?>` 宣告時，編碼即落回 `'iso-8859-1'`；因 `iso-8859-1` 對任意 `0x00–0xFF` 位元組皆不會拋出 `UnicodeDecodeError`，UTF-8 中文便被直接解碼為亂碼而不會繼續嘗試 `'utf-8'`。

## Proposed Solution

在 `_build_feed_response_headers` 中，當原 HTTP 回應缺少或為空的 `Content-Type` 時，補上不含 `charset` 參數的預設媒體類型 `"application/xml"`。此舉讓 `feedparser.encodings.convert_to_utf8` 進入 `application/xml` 分支（`http_encoding or xml_encoding or 'utf-8'`），直接消除根因：

- 原回應無 `Content-Type` 且 XML 無編碼宣告時，`http_encoding` 與 `xml_encoding` 皆為空，正確預設以 `'utf-8'` 解碼，不再產生 `NonXMLContentType` 假性警告。
- 原回應無 `Content-Type` 但 XML 帶有 `<?xml ... encoding="..."?>` 宣告（如 `iso-8859-1`）時，`http_encoding` 為空，仍優先採用 XML 宣告編碼。
- 原回應已有 `Content-Type` 時完整保留，且 `content-location` 照常傳遞，維持相對 `<link>` 基底解析行為。

## Success Criteria

- 新增測試驗證：無 HTTP `Content-Type` 且無 `<?xml ...?>` 宣告的 UTF-8 中文 Atom Feed，經 `fetch_latest_articles` 解析後 `Article.title`、分類與標籤皆無亂碼。
- 執行 `uv run pytest tests/test_atom_fetcher.py`，既有測試（含 `iso-8859-1` XML 編碼宣告、相對 `<link>` 基底解析、非 XML 純文字拋出 `FeedParseError`）與新增測試全數通過。
- 執行 `uv run ruff check src tests` 通過且無新增警告。

## Impact

- Affected specs: fetch-latest-articles
- Affected code:
  - Modified:
    - `src/`：`src/github_profile/fetchers/atom.py`
    - `tests/`：`tests/test_atom_fetcher.py`
  - New: 無
  - Removed: 無
