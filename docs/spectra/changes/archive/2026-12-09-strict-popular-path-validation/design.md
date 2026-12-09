## Context

`github_profile.fetchers.popular.normalize_popular_path` 負責將 Popular API `data.month` 中的文章 `path` 正規化為標準 `/<segments>/` 格式，並過濾非文章路徑的 URL 與遍歷字串。既有決策（`fetch-popular-articles` / `3. Path 正規化與無效路徑／去重／連續排名規則`）已定義拒絕含 `scheme`、`netloc` 或 `//` 開頭的路徑，但現有實作加入了未記載於規格的 `"." in parsed.netloc` heuristic，且僅在 `unquote` 前檢查 `urlparse` 結果，導致 `//localhost/AI/post/` 與 `https%3A//evil.com/AI/post/` 等輸入可繞過檢查；同時 `fetch-popular-articles` 規格範例表與測試也混入了 `"//Other//Tool/Unix-imestamp-Conversion/"` 等 `//` 開頭範例。

## Goals / Non-Goals

**Goals:**
- 嚴格拒絕所有 `//` 開頭與任何非空 `netloc` 的路徑（移除 `"." in parsed.netloc` heuristic），僅保留路徑內部重複斜線的摺疊行為。
- 攔截以 percent-encoding 形式繞過檢查的完整 URL 與協定相對 URL（例如 `https%3A//evil.com/AI/post/`、`%2F%2Fevil.com/AI/post/`）。
- 對齊 `fetch-popular-articles` 規格條文、範例表與單元測試，確保三者對 `//` 前綴與編碼 URL 的判定完全一致。

**Non-Goals:**
- 不修改 `PopularArticle` Pydantic 模型、Ranking 邏輯或 `fetch_popular_articles` 的 API 錯誤處理。
- 不修改 `docs/spectra/changes/archive/` 下的歷史封存文件。
- 不處理雙重以上巢狀編碼（例如 `%253A`）或其他非 Popular API 路徑正規化函式（如 `atom.py`）。

## Decisions

### 嚴格拒絕所有雙斜線前綴與任何非空主機名稱

- **選擇**：移除 `normalize_popular_path` 中針對 `text.startswith("//")` 的 `"." in parsed.netloc` heuristic 與前導雙斜線重寫邏輯，只要原始或解碼後以 `//` 開頭或含非空 `netloc` 即回傳 `None`，僅對單斜線開頭或無前導斜線的路徑摺疊內部重複斜線（例如 `"/Other//Tool/Unix-imestamp-Conversion/"`）。
- **理由**：`"." in parsed.netloc` 未記載於規格且與既有決策衝突，會放行 `//localhost/...` 或內網主機名稱，將協定相對 URL 誤存為文章路徑。
- **替代方案**：僅在 `"." in parsed.netloc` 或常見主機名清單時拒絕（已拒絕：屬黑名單 heuristic，無法覆蓋所有無點號主機且持續與規格「拒絕 `//` prefix」條文矛盾）。

### 雙階段結構檢查並保留先解析後解碼路徑擷取

- **選擇**：維持先對 `text = raw_path.strip()` 執行 `urlparse(text)` 並以 `parsed.path` 進行後續 `unquote(parsed.path)` 與分段；同時額外對 `decoded_raw = unquote(text).strip()` 執行 `urlparse(decoded_raw)`，只要 `parsed.scheme`、`decoded_parsed.scheme`、`parsed.netloc`、`decoded_parsed.netloc` 任一非空，或 `text.startswith("//")`、`decoded_raw.startswith("//")` 為真，即回傳 `None`。
- **理由**：若先全域 `unquote` 再 `urlparse`，會將路徑中已編碼的 `%3F` 或 `%23` 誤認為 query 或 fragment 分隔符而截斷文章路徑；採用雙階段結構檢查既能攔截 `https%3A//...`、`%2F%2F...` 與 `%20//...` 等編碼繞過，又能維持既有 `?query` / `#fragment` 剝除語意。
- **替代方案**：先對整個輸入執行 `unquote` 再呼叫一次 `urlparse`（已拒絕：會改變 `%3F` / `%23` 的解析邊界，造成合法含編碼特殊字元的路徑被誤截）。

## Implementation Contract

- **Observable behavior**：`normalize_popular_path(raw_path)` 對任何以 `//` 開頭（包含 `///`）、含非空 `scheme` 或非空 `netloc` 的輸入，以及經單次 `unquote` 與 `.strip()` 後呈現上述任一特徵的輸入，一律回傳 `None`；`fetch_popular_articles` 遇到上述無效路徑時依既有邏輯以 `logger.warning` 記錄並略過，不納入回傳清單。有效路徑（如 `"/Other//Tool/Unix-imestamp-Conversion/"`、`"AI//%4dy-Post"`）仍摺疊內部重複斜線、保留大小寫並回傳標準 `/<segments>/` 字串。
- **Interface & data shape**：維持 `normalize_popular_path(raw_path: object) -> str | None` 與 `fetch_popular_articles(...) -> list[PopularArticle]` 函式簽章與回傳型別不變。
- **Failure modes**：`urlparse(text)` 或 `urlparse(decoded_raw)` 拋出 `ValueError`（例如無效 IPv6 bracket）時回傳 `None`，不中斷整體 Popular API 資料抓取流程。
- **Acceptance criteria**：
  - `uv run pytest` 全數通過，且 `test_normalize_popular_path_cases` 覆蓋 `"/Other//Tool/Unix-imestamp-Conversion/" -> "/Other/Tool/Unix-imestamp-Conversion/"`、`"//Other//Tool/Unix-imestamp-Conversion/" -> None`、`"//localhost/AI/post/" -> None`、`"//cdn.example.com/AI/post/" -> None`、`"%2F%2Fevil.com/AI/post/" -> None`、`"https%3A//evil.com/AI/post/" -> None`、`"https%3A%2F%2Fevil.com%2FAI%2Fpost%2F" -> None`。
  - `uv run ruff check` 與 `uv run ruff format --check` 通過。
- **Scope boundaries**：
  - In scope：`src/github_profile/fetchers/popular.py` 的 `normalize_popular_path`、`docs/spectra/specs/fetch-popular-articles/spec.md` 的範例與條文對齊、`tests/test_popular_fetcher.py` 的正規化與去重測試。
  - Out of scope：`src/github_profile/fetchers/atom.py`、`src/github_profile/models/popular_article.py`、`docs/spectra/changes/archive/` 下任何文件。

## Risks / Trade-offs

- **既有測試案例異動**：若外部依賴或既有測試預期 `"//AI//%4dy-Post/"` 會被正規化為 `"/AI/My-Post/"`，本變更將使其改為被拒絕；緩解方式為同步更新 `tests/test_popular_fetcher.py` 並於規格範例表明確區分單斜線內部重複斜線與 `//` 前綴。
