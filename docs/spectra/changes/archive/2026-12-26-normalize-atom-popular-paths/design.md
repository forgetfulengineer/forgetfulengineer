## Context

在熱門文章 metadata 整合流程中（依循 `algolia-api-integration` 既有決策），系統先從 Popular API 取得經過 `normalize_popular_path()` 正規化後的 `PopularArticle`（其 `path` 為解碼後 Unicode 的 `/<segments>/` 格式），再透過 `fetch_popular_article_results()` 呼叫 `fetch_articles_by_paths()` 查找完整 Atom Feed，未命中者才送往 Algolia。

目前 `atom.py` 的 `_fetch_articles_by_paths()` 與 `popular_articles.py` 的 `atom_by_path` 直接使用 `urlparse(str(entry.url)).path` 與 `urlsplit(str(article.url)).path`（保留 percent-encoded 字元），造成與 `PopularArticle.path` 不匹配；同時 `_fetch_articles_by_paths()` 使用 `setdefault()` 索引重複 URL，固定保留 Feed 中先出現的 entry 而未比較 `published_at`。

## Goals / Non-Goals

**Goals:**

- 讓 Atom entry URL path、傳入 `fetch_articles_by_paths()` 的查詢 `paths` 與協調器 `atom_by_path` 索引鍵統一採用 `normalize_popular_path()` 的 canonical path 規則。
- 當 Atom Feed 出現相同 canonical path 的多個 entry 時，保留完整 `published_at` 時間最新者的 metadata；時間相同時維持穩定且明確的既有順序（保留 Feed 先出現者）。

**Non-Goals:**

- 不修改 `PopularArticle`、`Article` 或 `PopularArticleResult` 模型欄位與驗證規則（延續 `validate-popular-article-canonical-path` 與 `algolia-api-integration` 決策）。
- 不調整 `fetch_latest_articles()` 的抓取、排序或回傳契約。
- 不調整 Popular API 的排名、去重或輸出順序。
- 不修改 Algolia 查詢與驗證邏輯。

## Decisions

### 複用 `normalize_popular_path` 作為 Atom 與協調器的唯一 Canonical Path 正規化器

- **選擇**：在 `src/github_profile/fetchers/atom.py` 與 `src/github_profile/fetchers/popular_articles.py` 直接呼叫 `github_profile.fetchers.popular.normalize_popular_path()`，對 `urlsplit(str(url)).path`（及傳入 `fetch_articles_by_paths()` 的 `paths`）進行正規化，並僅將結果作為比對與字典索引鍵；若 `normalize_popular_path()` 回傳 `None`，則略過該筆路徑。`Article.url` 本身維持原始 `HttpUrl` 不變。
- **依據**：`PopularArticle.path` 與 `algolia.py` 皆已使用 `normalize_popular_path()`，直接複用可確保大小寫保留、路徑階層、Unicode 解碼與 `?`→`%3F` / `#`→`%23` 保留字元編碼規則在整個熱門文章管線中完全一致，避免重複實作造成行為漂移。
- **替代方案**：在 `atom.py` 自行以 `unquote()` 實作局部解碼（已拒絕：無法保證與 `normalize_popular_path()` 的斜線折疊、保留字元 `%3F`/`%23` 與無效路徑拒絕規則完全同步）。

### 在 `fetch_articles_by_paths` 同步正規化輸入查詢路徑集合

- **選擇**：`fetch_articles_by_paths()` 將傳入的 `paths` 逐一透過 `normalize_popular_path()` 正規化並過濾 `None` 後再建立查詢集合傳給 `_fetch_articles_by_paths()`。
- **依據**：從協調器傳入的 `PopularArticle.path` 本就符合 canonical 格式，此步驟對協調器無額外副作用，同時可讓直接呼叫 `fetch_articles_by_paths()` 的程式或測試在傳入 percent-encoded 或未正規化路徑時獲得一致結果。
- **替代方案**：假設所有呼叫端皆已先正規化 `paths`（已拒絕：直接呼叫端傳入 percent-encoded URL path 時仍會漏配）。

### 重複 Canonical Path 以嚴格大於比較 `published_at` 選取最新者

- **選擇**：在 `_fetch_articles_by_paths()` 建立 `entries` 索引時，將 `entries.setdefault(...)` 改為比較 `_ParsedEntry.published_at`（UTC `datetime`）：僅當 `existing is None or entry.published_at > existing.published_at` 時寫入或更新 `entries[canonical_path]`。
- **依據**：保留完整 `published_at`（含時分秒）最新者的 `title`、`published`（date）、`categories` 與 `tags`；使用嚴格大於 `>` 可確保當兩筆 entry 的 `published_at` 完全相同時不覆蓋既有項目，維持保留 Feed 先出現 entry 的穩定既有順序。
- **替代方案**：先將全部 Feed entries 依 `published_at` 降冪排序再以 `setdefault()` 過濾（已拒絕：不需額外排序整份 Feed 即可達成相同結果，且嚴格大於比較更直觀且維持同時間穩定性）。

## Implementation Contract

- **Behavior**：
  - 當 Popular API 回傳 decoded Unicode 路徑（或含大小寫、多層路徑、`%3F`／`%23` 保留字元的 canonical path），而 Atom Feed 對應 `<link>` 使用 percent-encoded Unicode URL 時，`fetch_articles_by_paths()` 與 `fetch_popular_article_results()` 皆須成功配對該文章，且協調器將其標記為 `metadata_source == "atom"` 而不觸發 Algolia 查詢。
  - 當 Atom Feed 內存在多筆對應同一 canonical path 的 entry 時，`fetch_articles_by_paths()` 須回傳 `published_at` 最新一筆的 `title`、`published`、`categories` 與 `tags`；若 `published_at` 相同，須保留 Feed 中先出現的 entry。
  - 不同 canonical path（包含僅大小寫不同或不同路徑階層）不得被錯誤合併。
  - Popular API 排名順序、`PopularArticleResult` 順序及 `Article.url` 原始序列化值維持不變。
- **Interface / Data Shape**：
  - `fetch_articles_by_paths(paths, feed_url=..., *, client=..., timeout=...) -> list[Article]`、`fetch_popular_article_results(...) -> list[PopularArticleResult]` 簽名與回傳模型欄位維持不變。
  - `normalize_popular_path(raw_path)` 回傳 `None` 的無效或根路徑（如 `"/"`、含空白段）不納入 Atom 索引鍵與查詢集合。
- **Failure Modes**：
  - 延續既有 `FeedParseError`、`httpx.RequestError` 與 `ValueError`（無效 `timeout`）錯誤行為，不新增靜默吞錯。
- **Acceptance Criteria**：
  - `uv run pytest tests/test_atom_fetcher.py tests/test_popular_articles.py` 全數通過。
  - `uv run ruff check src tests` 通過。
- **Scope Boundaries**：
  - In scope：`src/github_profile/fetchers/atom.py`（`_fetch_articles_by_paths`、`fetch_articles_by_paths`）、`src/github_profile/fetchers/popular_articles.py`（`fetch_popular_article_results` 中的 `atom_by_path` 鍵建立），以及對應單元測試 `tests/test_atom_fetcher.py`、`tests/test_popular_articles.py`。
  - Out of scope：`normalize_popular_path()` 規則本身、`fetch_latest_articles()`、`algolia.py`、Pydantic 模型與 CLI / README 產生器。

## Risks / Trade-offs

- [依賴 `popular.py` 導入可能造成模組耦合] → `algolia.py` 已採用相同方式導入 `normalize_popular_path`，`popular.py` 不依賴 `atom.py` 或 `popular_articles.py`，無循環依賴風險。
- [相同 canonical path 含不同 `?query` 或 `#fragment` 的 Feed entry 會被視為同一路徑] → 符合 `normalize_popular_path()` 既有設計（query 與 fragment 不屬於文章 canonical path 識別），並依 `published_at` 選取最新 metadata。
