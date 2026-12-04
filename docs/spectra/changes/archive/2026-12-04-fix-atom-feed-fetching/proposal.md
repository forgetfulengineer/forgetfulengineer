## Problem

`fetch_latest_articles` 在實務執行時面對下列四種常見 Atom Feed 情境會發生非預期失敗或誤判：

1. 當 Feed URL 回應 HTTP `3xx` 轉址時，未跟隨轉址即觸發 `httpx.HTTPStatusError`。
2. 當伺服器回傳非 `<` 開頭的非 XML 文本，或回傳未在 HTTP `Content-Type` 宣告編碼的非 UTF-8 XML 時，`feedparser` 會誤將字串當成 URL／檔案路徑嘗試外部讀取，或因提前解碼而損壞字元。
3. 當 Atom Feed 的 `<entry><link href="..."/></entry>` 使用相對路徑且未帶 `xml:base` 時，解析後的連結無法通過 `Article.url`（`HttpUrl`）驗證而被靜默排除。
4. 當 `feedparser` 回報 `bozo` 錯誤或缺少 `version` 且勉強解析出殘缺（皆無法通過 `_parse_entry` 驗證）的 entry 時，函式不會拋出 `FeedParseError`，而是回傳空列表 `[]`，使下游誤將解析異常當成合法空 Feed。

## Root Cause

`src/github_profile/fetchers/atom.py` 中的 `_fetch_and_build_articles` 存在四處實作缺陷：

1. **未啟用轉址跟隨**：呼叫 `client.get(feed_url)` 時未指定 `follow_redirects=True`，而 `httpx.Client` 預設不跟隨轉址。
2. **傳入已解碼字串給解析器**：呼叫 `feedparser.parse(response.text)` 傳入 `str` 而非原始位元組 `response.content`，導致 `feedparser` 依字串內容猜測來源類型，且繞過 XML 宣告的編碼偵測。
3. **缺少基底 URI 資訊**：呼叫 `feedparser.parse` 時未透過 `response_headers` 提供絕對的 `content-location`，使缺乏 `xml:base` 的相對 `<link>` 無法展開為絕對網址。
4. **錯誤檢查早於 entry 驗證**：`FeedParseError` 的判斷在 `_parse_entry` 過濾之前執行且僅檢查 `parsed.entries` 是否為空，忽略了「原始 entry 存在但全部驗證失敗」的情況。

## Proposed Solution

修正 `_fetch_and_build_articles` 的 HTTP 擷取、Feed 解析輸入與失敗判定順序，直接消除上述四項根因：

1. 在 `client.get(feed_url, follow_redirects=True)` 明確啟用轉址跟隨，確保無論使用內部建立或外部注入的 `httpx.Client` 皆一致跟隨 `3xx` 轉址（與 `_check_cover_status` 的行為對齊）。
2. 將 `response.content`（`bytes`）連同正規化後的 `response_headers`（保留 `content-type` 並提供轉址後最終絕對 `content-location`）傳入 `feedparser.parse`，避免路徑／URL 誤判並支援 XML 宣告編碼與相對 `<link>` 解析。
3. 將 `FeedParseError` 檢查移至 `_parse_entry` 驗證迴圈之後，改以過濾後的有效 `_ParsedEntry` 列表是否為空作為判定依據。

## Success Criteria

- `uv run pytest tests/test_atom_fetcher.py` 全數通過，涵蓋：
  - HTTP `3xx` 轉址跟隨並成功解析目標 Atom Feed。
  - 非 `<` 開頭的非 XML 位元組串流不觸發外部檔案／URL 讀取且正確拋出 `FeedParseError`。
  - 未在 HTTP 標頭宣告編碼的非 UTF-8 XML（如 `encoding="iso-8859-1"` 或 `utf-16`）可正確解碼並建構 `Article`。
  - 缺乏 `xml:base` 的相對 `<link>` 可依最終回應 URL 解析為有效絕對網址。
  - `bozo` 異常或缺少 `version` 且僅含無效殘缺 entry 時拋出 `FeedParseError`，而合法空 Feed 仍回傳 `[]`。
- `uv run pytest`、`uv run ruff check .` 與 `uv run ruff format --check .` 皆以 exit code 0 通過。

## Impact

- Affected specs: `fetch-latest-articles`
- Affected code:
  - src/:
    - Modified: `src/github_profile/fetchers/atom.py`
  - tests/:
    - Modified: `tests/test_atom_fetcher.py`
  - New: none
  - Removed: none
