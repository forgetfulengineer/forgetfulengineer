## Problem

`src/github_profile/fetchers/atom.py` 目前存在兩個可觀測的缺陷：

1. **警告日誌洩漏完整 URL 資訊**：當 Atom entry 缺少或包含無效 `published` 時間戳、通過 `Article` 驗證失敗，或 URL path 無法正規化時，warning log 會直接輸出未遮罩的 `entry.get("link")` 與 `entry.url`（Pydantic `HttpUrl` 會保留 userinfo、query 與 fragment），且 `ValidationError` 的預設字串表示法會帶出 `input_value`。
2. **畸形 URL 導致 `resolve_cover_url()` 拋出例外**：公開函式 `resolve_cover_url()` 接收任意 `article_url: str`，遇到未閉合 IPv6 括號（例如 `http://[::1`）時會拋出 `ValueError: Invalid IPv6 URL`，而非安全回傳預設封面 `FALLBACK_COVER_URL`。

## Root Cause

- `_parse_entry()` 在兩處 `logger.warning()` 直接傳入原始 `entry.get("link")`，並在 `Article(...)` 驗證失敗時直接輸出包含 `input_value` 的完整 `ValidationError` 字串，未遮罩 URL 憑證或查詢參數。
- `_fetch_atom_entries()` 在 `normalize_popular_path()` 回傳 `None` 時，直接將未遮罩的 `entry.url` 傳入 `logger.warning()`，而未重用同檔案已從 `github_profile.fetchers.popular` 匯入的 `_sanitize_url_for_error()`。
- `resolve_cover_url()` 呼叫 `urlparse(article_url).path` 時未捕捉 `ValueError`（對照 `_extract_categories_and_tags()` 已有捕捉 `urlparse(scheme).path` 的 `ValueError`）。

## Proposed Solution

- 重用 `atom.py` 已匯入的 `_sanitize_url_for_error()`，於 `_fetch_atom_entries()` 記錄無法正規化的 entry URL 時先執行遮罩。
- 於 `_parse_entry()` 的兩個 warning 分支，對非空字串 `link` 以 inline 判斷呼叫 `_sanitize_url_for_error()`（保留 `None` / 空白值可辨識，不新增額外 helper）；`ValidationError` 改輸出不含 `input_value` 的欄位錯誤摘要，消除透過 `url` 驗證失敗訊息洩漏原始 URL 的路徑。
- 於 `resolve_cover_url()` 以 `try ... except ValueError` 包裹 `urlparse(article_url).path`，捕捉例外時直接回傳 `FALLBACK_COVER_URL`，不發出任何 HTTP 請求。

以上修正皆直接移除根因，並非僅壓制錯誤症狀。與既有決策 `reject-incomplete-atom-feed` / `2. 重用 _sanitize_url_for_error() 遮罩 FeedParseError 中的 feed_url` 一致，不修改 `popular.py` 中 `_sanitize_url_for_error()` 的既有行為與簽名。

## Success Criteria

- `uv run pytest tests/test_atom_fetcher.py` 全數通過，包含新增案例：
  - 含 userinfo / query / fragment 的 non-normalizable URL（`https://user:secret@example.com/?token=abc#frag`）觸發 warning 時，日誌不含 `user`、`secret`、`token=abc`、`frag`。
  - 含 userinfo / query / fragment 的無效 `published` entry 觸發 warning 時，日誌不含 `user`、`secret`、`token=abc`、`frag`。
  - 含 userinfo / query / fragment 且觸發 `Article` `ValidationError` 的 entry（例如無效 `url` 含憑證與查詢參數）觸發 warning 時，日誌不含 `user`、`secret`、`token=abc`、`frag`。
  - `resolve_cover_url("http://[::1", client=client)` 不拋出例外、零 HTTP 請求，並回傳 `FALLBACK_COVER_URL`。
- `uv run ruff check` 與 `uv run ruff format --check` 通過且零錯誤。

## Impact

- Affected specs: `fetch-latest-articles`
- Affected code:
  - Modified:
    - `src/`：`src/github_profile/fetchers/atom.py`
    - `tests/`：`tests/test_atom_fetcher.py`
  - New: 無
  - Removed: 無
- 風險與相容性：不變更 `ParsedAtomEntry` 欄位型別、`fetch_atom_entries()` 回傳結構、`resolve_cover_url()` 公開簽名或既有正常 URL 行為，無資料遷移需求。
