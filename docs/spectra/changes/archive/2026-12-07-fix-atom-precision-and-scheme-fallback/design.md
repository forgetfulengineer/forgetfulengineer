## Context

`src/github_profile/fetchers/atom.py` 負責抓取並解析 Atom/RSS Feed，在內部以完整 UTC naive `datetime` 排序與去重後，再轉換為 `Article` 模型輸出。目前在高精度時間戳記與畸形分類 `scheme` URI 上存在兩個解析缺陷，需在不改變公開介面與 `Article` 資料模型的前提下修正。

## Goals / Non-Goals

**Goals:**

- 保留 Atom entry `published` ISO-8601 時間字串的小數秒（微秒）精度，確保同秒內多篇文章排序與同 URL 去重結果正確。
- 維持對非 ISO-8601 日期格式（如 RFC 2822）與僅含 `published_parsed` 資料的既有相容性。
- 在分類 `scheme` 語法異常導致 `urlparse` 拋出 `ValueError` 時安全略過該筆 `<category>`，不中斷整筆文章或整份 Feed 的解析。

**Non-Goals:**

- 不變更 `Article` Pydantic 模型欄位（`published` 仍維持 UTC `date`）或 `fetch_latest_articles` 的公開函式簽名。
- 不為 `updated` 欄位增加解析或排序邏輯，亦不自行撰寫非標準日期字串解析器。
- 不修改 Cover URL 解析邏輯（`_resolve_cover_url` 僅處理已通過 Pydantic `HttpUrl` 驗證的 URL）。

## Decisions

### 1. 優先解析原始 ISO-8601 published 字串並保留 published_parsed 作為 Fallback

- **選擇**：在 `_parse_published` 中優先檢查 `entry.get("published")`；若為非空白字串，先以 `datetime.fromisoformat` 解析並正規化為 UTC naive `datetime`（保留微秒）。僅當 `published` 缺失、非字串、空白，或 `fromisoformat` 拋出 `ValueError` 時，才 fallback 至 `entry.get("published_parsed")`（取前 6 欄整數秒建立 UTC naive `datetime`）。
- **理由**：承接 `fetch-latest-articles` 決策「2. 精簡 `Article` 模型與 UTC `date` 日期正規化」，Python 3.14 的 `datetime.fromisoformat` 原生支援 `Z`、時區偏移與小數秒，能直接補足 `feedparser` `time.struct_time` 僅有整數秒的限制，同時透過 fallback 保留對 RFC 2822 等格式的相容性。
- **替代方案**：
  - `fromisoformat` 失敗即回傳 `None`（已拒絕：會導致既有可被 `published_parsed` 解析的非 ISO-8601 Feed 失效）。
  - 自行以正則表達式擷取小數秒並疊加至 `published_parsed`（已拒絕：增加解析複雜度且重複造輪子）。

### 2. 以 ValueError 捕捉畸形 category scheme 並記錄警告後略過

- **選擇**：在 `_extract_categories_and_tags` 中以 `try ... except ValueError` 包裹 `urlparse(scheme)`；若拋出 `ValueError`，以 `logger.warning` 記錄異常 `scheme` 與錯誤原因後 `continue` 略過該筆 `<category>`。
- **理由**：承接 `fetch-latest-articles` 決策「3. 依 `category.scheme` 路徑分類並忽略未預期值」，單筆異常分類不應影響文章其餘有效分類或整份 Feed 的解析；記錄警告則可在不影響正常輸出的前提下保留來源資料異常的可觀測性。
- **替代方案**：
  - 靜默略過不記錄警告（已拒絕：不利於排查來源 Feed 畸形資料）。
  - 改以純字串搜尋 `/categories/` 或 `/tags/` 取代 `urlparse`（已拒絕：無法準確區分 URI `path` 與 query/fragment）。

## Implementation Contract

- **Behavior**：
  - 當 Feed 包含多筆同秒但不同小數秒的 ISO-8601 `published` 文章時，`fetch_latest_articles` 須依完整微秒精度由新到舊排序，且同 URL 去重須保留較新的一筆。
  - 當 `published` 為非 ISO-8601 格式（例如 RFC 2822）但可被 `feedparser` 解析為 `published_parsed` 時，文章仍須正常解析與回傳。
  - 當 `<category>` 的 `scheme` 觸發 `urlparse` `ValueError` 時，僅該 `<category>` 被忽略並記錄警告，同篇文章的其他有效分類與整份 Feed 解析流程不受影響。
- **Interface / data shape**：
  - `fetch_latest_articles(...) -> list[Article]`、`_parse_published(entry: feedparser.FeedParserDict) -> datetime | None`、`_extract_categories_and_tags(entry: feedparser.FeedParserDict) -> tuple[list[str], list[str]]` 之函式簽名與 `Article` 模型結構維持不變。
- **Failure modes**：
  - `datetime.fromisoformat` 拋出 `ValueError` 時不向外逸出，改走 `published_parsed` fallback；兩者皆無效才回傳 `None` 並於 `_parse_entry` 記錄警告排除該 entry。
  - `urlparse(scheme)` 拋出 `ValueError` 時記錄 `logger.warning` 並略過該筆分類，不拋出例外。
- **Acceptance criteria**：
  - `uv run pytest tests/test_atom_fetcher.py` 全部通過，且涵蓋同秒微秒排序、同秒微秒同 URL 去重、非 ISO-8601 fallback 與畸形 `scheme` 容錯測試。
  - `uv run ruff check src tests` 與 `uv run ruff format --check src tests` 通過。
- **Scope boundaries**：
  - **In scope**：`src/github_profile/fetchers/atom.py` 內的 `_parse_published` 與 `_extract_categories_and_tags` 實作調整，以及 `tests/test_atom_fetcher.py` 的對應測試案例。
  - **Out of scope**：`Article` 模型、JSON 儲存模組、README 模板生成器、GitHub Actions workflow 與既有測試夾具外之其他檔案。

## Risks / Trade-offs

- `[Risk] 無時區標記的 ISO-8601 字串經 fromisoformat 解析後為 naive datetime，視同 UTC 處理` → `Mitigation`：Atom 規範要求 RFC 3339 含時區資訊，且此行為與既有 `published_parsed` 假設 UTC 的邏輯一致，無行為倒退。
