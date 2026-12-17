## Context

`normalize_popular_path`（位於 `src/github_profile/fetchers/popular.py`）負責將 Popular API `data.month` 回傳的路徑正規化為統一的 `/<segments>/` 格式並供 `fetch_popular_articles` 去重。現行實作使用 `urllib.parse.urlparse`，並於取得 `parsed.path` 後直接呼叫 `unquote` 重組路徑。

這導致兩項問題：
- 依 RFC 1808，`urlparse` 會把路徑最後一段中的 `;...` 拆進 `params`，使 `"/AI/post;v=1"` 變成 `"/AI/post/"`，而編碼形式 `"/AI/post%3Bv=1"` 則解碼成 `"/AI/post;v=1/"`，造成同義路徑無法去重。
- 直接對 `parsed.path` 執行 `unquote` 並組合字串，會使 `%3F` 與 `%23` 還原為字面 `?` 與 `#`（例如 `"/AI/post%3Fx=1/"` 變成 `"/AI/post?x=1/"`），若下游再次解析該路徑會將其誤判為 query 或 fragment 分隔符而截斷。

## Goals / Non-Goals

**Goals (In Scope):**
- 將 `normalize_popular_path` 中的 `urlparse` 替換為 `urlsplit`（依 RFC 3986 不獨立解析 `;params`），確保尾段 `;...` 保留在 `path` 中，同時維持剝除 `?query`、`#fragment` 與雙階段 `scheme`／`netloc` 安全檢查。
- 在 `unquote(parsed.path)` 與分段檢查（含 `.`、`..` 拒絕）之後、重組 canonical 路徑前，將每個 segment 中的字面 `?` 與 `#` 重新編碼為 `%3F` 與 `%23`。
- 補充對應單元測試案例並同步更新 `fetch-popular-articles` 規格。

**Non-Goals (Out of Scope):**
- 不變更 `PopularArticle` Pydantic 模型、Ranking 邏輯或 `fetch_popular_articles` 的 HTTP 錯誤處理與重試策略。
- 不處理雙重以上巢狀編碼（如 `%253F`）或除 `?`、`#` 以外的其他保留字元重編碼。
- 不修改 `atom.py` 或其他模組的 URL 解析函式。

## Decisions

### 1. 改用 `urlsplit` 取代 `urlparse` 以保留路徑尾段分號參數

**Supersedes**: fetch-popular-articles / 3. Path 正規化與無效路徑／去重／連續排名規則

- **選擇**：將 `normalize_popular_path` 中對原始輸入 `text` 與解碼後 `decoded_raw` 的解析函式，從 `urllib.parse.urlparse` 替換為 `urllib.parse.urlsplit`。
- **理由**：`urlsplit` 依 RFC 3986 解析 URI，不會將路徑最後一段中的 `;...` 剝離為 `params` 欄位，可讓 `"/AI/post;v=1"` 與 `"/AI/post%3Bv=1"` 皆統一正規化為 `"/AI/post;v=1/"` 並正確去重；同時保留剝除 `?query`、`#fragment`、檢查 `scheme`／`netloc` 以及對畸形 URL 拋出 `ValueError` 的既有行為。
- **替代方案**：手動將 `parsed.params` 拼回 `parsed.path`（已拒絕：仍須處理 `;` 出現在最後一段且僅為 `urlparse` RFC 1808 遺留行為的特殊補丁，直接改用 `urlsplit` 更簡潔且符合現代標準）。

### 2. 重組路徑段前重新編碼 `?` 與 `#` 以保留 `%3F`／`%23` 語意

**Supersedes**: strict-popular-path-validation / 雙階段結構檢查並保留先解析後解碼路徑擷取

- **選擇**：維持先執行雙階段 `urlsplit` 檢查、再對 `parsed.path` 執行 `unquote`、依 `/` 分段並拒絕 `.`／`..` 的既有流程；在組合 `f"/{'/'.join(safe_segments)}/"` 前，對每個 segment 執行 `segment.replace("?", "%3F").replace("#", "%23")`。
- **理由**：由於 `urlsplit` 已先切出 `?query` 與 `#fragment`，`parsed.path` 本身不可能包含字面 `?` 或 `#`；因此在 `unquote(parsed.path)` 後出現於 segment 內的 `?` 與 `#` 必然源自輸入中的 `%3F`／`%23`（含小寫 `%3f`）。將其統一重新編碼為大寫 `%3F` 與 `%23`，既能維持既有的雙階段結構安全檢查，又能避免輸出結果在下游再次被誤認為 query／fragment 分隔符。
- **替代方案**：改用 `urllib.parse.quote` 對整個 segment 重新編碼（已拒絕：會將原本已合法解碼的非 ASCII 字元或未編碼安全字元一併轉碼，改變既有輸出格式與測試預期）。

## Implementation Contract

- **目標介面**：`normalize_popular_path(raw_path: object) -> str | None`（由 `github_profile.fetchers.popular` 定義並透過 `github_profile.fetchers` 匯出）。
- **可觀察行為與資料格式**：
  - 輸入為非字串、`strip()` 後空字串、僅 `"/"`、含 `scheme`、含非空 `netloc`、原始或解碼後以 `"//"` 開頭、拋出 `ValueError`、或任一 segment 為 `"."`／`".."` 時，回傳 `None`。
  - 有效輸入剝除 `?query` 與 `#fragment` 後，保留路徑各段中的 `;`（不因尾段 `;params` 而遺失），解碼百分號編碼並摺疊重複斜線後，將每個 segment 中的 `?` 與 `#` 重新編碼為 `%3F` 與 `%23`，最終回傳 `/<segments>/` 格式字串。
  - `fetch_popular_articles` 依正規化結果去重並維持 1-based 連續 `rank`。
- **範圍邊界**：
  - In scope：`normalize_popular_path` 的 `urlsplit` 替換與 `?`／`#` 重編碼邏輯、`test_normalize_popular_path_cases` 測試案例擴充、`fetch-popular-articles` 規格同步。
  - Out of scope：`PopularArticle` 模型、`fetch_popular_articles` HTTP 錯誤處理、多層巢狀編碼（`%253F`）、`atom.py`。
- **驗收條件**：
  - `uv run pytest` 全數通過，且 `test_normalize_popular_path_cases` 覆蓋 `"/AI/post;v=1"`、`"/AI/post%3Bv=1"`、`"/AI/post;v=1?q=1#top"`（皆輸出 `"/AI/post;v=1/"`）、`"/AI/post%3Fx=1/"`（輸出 `"/AI/post%3Fx=1/"`）與 `"/AI/post%23top/"`（輸出 `"/AI/post%23top/"`）。
  - `uv run ruff check` 與 `uv run ruff format --check` 退出碼為 `0`。

## Risks / Trade-offs

- [依賴 `replace("?", "%3F").replace("#", "%23")` 僅保護 `?` 與 `#` 兩個分隔符] → 本變更明確聚焦於防範 query／fragment 截斷風險，符合最小修正範圍；若未來需處理其他保留字元可再擴充對照表，不影響目前介面相容性。

## Migration Plan

不涉及既有 JSON schema 變更或資料遷移，部署後於下次執行 Popular API 抓取時自動套用新規範化邏輯。

## Open Questions

無。
