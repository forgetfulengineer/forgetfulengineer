## Context

`src/github_profile/fetchers/atom.py` 負責抓取 Atom Feed 並解析為 `ParsedAtomEntry`，另提供公開函式 `resolve_cover_url()` 驗證文章封面可用性。檔案已依既有決策（`reject-incomplete-atom-feed` / `2. 重用 _sanitize_url_for_error() 遮罩 FeedParseError 中的 feed_url`）從 `github_profile.fetchers.popular` 匯入 `_sanitize_url_for_error()`，但目前 `_parse_entry()` 與 `_fetch_atom_entries()` 內的 warning log 仍直接輸出未遮罩的 URL，且 `ValidationError` 的預設字串包含 `input_value`；同時 `resolve_cover_url()`（`refactor-fetcher-layer` / `2. 將 _resolve_cover_url() 提升為公開函式 resolve_cover_url()`）呼叫 `urlparse(article_url).path` 時未捕捉 `ValueError`。

## Goals / Non-Goals

**Goals:**

- 在 `_fetch_atom_entries()` 與 `_parse_entry()` 的 warning log 中遮罩 URL userinfo、query 與 fragment，避免憑證或敏感查詢參數寫入日誌。
- 確保 `_parse_entry()` 的 `Article` `ValidationError` warning log 不透過 `input_value` 洩漏原始 URL。
- 確保公開函式 `resolve_cover_url()` 遇到畸形 URL（例如未閉合 IPv6 括號）時不拋出 `ValueError`、不發出 HTTP 請求，直接回傳 `FALLBACK_COVER_URL`。

**Non-Goals:**

- 不變更 `ParsedAtomEntry` 的欄位定義或型別。
- 不變更 `popular.py` 中 `_sanitize_url_for_error()` 的既有行為與簽名。

## Decisions

### 1. 以 inline 條件重用 `_sanitize_url_for_error()` 遮罩 entry URL warning log

- **選擇**：
  - 在 `_fetch_atom_entries()` 記錄無法正規化的 URL path 時，改傳入 `_sanitize_url_for_error(str(entry.url))`。
  - 在 `_parse_entry()` 兩個 warning 分支中，僅在需要記錄 warning 時以 inline 判斷處理 `raw_link = entry.get("link")`：若 `isinstance(raw_link, str) and raw_link.strip()` 則呼叫 `_sanitize_url_for_error(raw_link)`，否則保留原值（如 `None` 或空字串），維持缺值可辨識性。
- **理由**：`_sanitize_url_for_error()` 已在檔案內匯入且通過測試，沿用既有規則可維持跨函式遮罩一致性；只有 2 個呼叫點，inline 寫法比額外 helper 更符合專案簡潔原則。
- **替代方案**：
  - 抽出 `_format_entry_link_for_log()` 並將缺值轉為 `"<missing>"`（已拒絕：無既有慣例、過度抽象）。
  - 無條件呼叫 `_sanitize_url_for_error(str(raw_link))`（已拒絕：會把 `None` / `""` 轉成 `"<redacted URL>"`，模糊缺值與畸形 URL 的差異）。

### 2. `_parse_entry()` 的 `ValidationError` warning 改輸出欄位錯誤摘要

- **選擇**：捕捉 `ValidationError as exc` 時，以 `exc.errors()` 組裝不含 `input_value` 的摘要（格式：`<loc>: <msg>` 以 `; ` 連接），不再直接將完整 `exc` 字串寫入 `logger.warning()`。
- **理由**：`Article` 的 `url: HttpUrl` 是唯一接收外部未驗證 URL 的欄位，當 URL 驗證失敗時 Pydantic v2 的預設 `str(exc)` 會將完整原始 URL 印在 `input_value` 中；若不收斂，僅遮罩第一個 `%s` 欄位仍會洩漏憑證與查詢參數。

### 3. `resolve_cover_url()` 捕捉 `urlparse()` 的 `ValueError` 並直接 fallback

- **選擇**：在 `resolve_cover_url()` 內以 `try ... except ValueError: return FALLBACK_COVER_URL` 包裹 `urlparse(article_url).path`，與同檔案 `_extract_categories_and_tags()` 處理 `urlparse(scheme).path` 的模式一致。
- **理由**：`resolve_cover_url()` 已公開匯出並接受任意 `article_url: str`，畸形 URL 不應拋出例外中斷呼叫端，也不應發出任何無效 HTTP 請求。

## Implementation Contract

- **In scope**：
  - `src/github_profile/fetchers/atom.py`：
    - `_fetch_atom_entries()` 跳過 non-normalizable path 時，warning log 必須以 `_sanitize_url_for_error(str(entry.url))` 遮罩 URL。
    - `_parse_entry()` 在缺少／無效 `published` 與 `Article` `ValidationError` 兩處 warning log 中，對非空字串 `link` 以 `_sanitize_url_for_error()` 遮罩並保留 `None` / 空白值原貌；`ValidationError` 必須只記錄欄位位置與錯誤訊息，不得包含 `input_value`。
    - `resolve_cover_url()` 在 `urlparse(article_url)` 拋出 `ValueError` 時，不得拋出例外、不得呼叫 `client.head` 或 `client.stream`，並直接回傳 `FALLBACK_COVER_URL`。
  - `tests/test_atom_fetcher.py`：
    - 新增針對 non-normalizable URL、無效 `published` URL、觸發 `Article` `ValidationError` 的含憑證 URL 之 warning log 遮罩斷言。
    - 新增 `resolve_cover_url("http://[::1", client=client)` 回傳 `FALLBACK_COVER_URL` 且零 HTTP 請求的測試案例。
- **Out of scope**：
  - `src/github_profile/fetchers/popular.py`、`src/github_profile/models/article.py`、`ParsedAtomEntry` 型別定義、`_extract_categories_and_tags()` 的 `scheme` warning log。
- **Acceptance criteria**：
  - `uv run pytest tests/test_atom_fetcher.py` 全部通過。
  - `uv run ruff check` 與 `uv run ruff format --check` 通過且零錯誤。

## Risks / Trade-offs

- [Warning log 不再包含 `ValidationError` 的 `input_value`] → 保留欄位位置（`loc`）與錯誤訊息（`msg`）以及遮罩後的 URL，足以除錯且不外洩憑證或敏感查詢參數。
- [`raw_link` 若為非字串且非 `None` 的異常物件，inline 條件會保留原值] → `feedparser` 正常回傳字串或缺失值，此風險可接受；不為假設性輸入增加複雜度。

## Migration Plan

純函式內部行為修補與單元測試擴充，無資料結構變更或部署遷移步驟；若需回滾，直接還原 `atom.py` 與 `test_atom_fetcher.py` 的對應 commit 即可。

## Open Questions

無。
