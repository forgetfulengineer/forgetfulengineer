## Context

本變更承接 `refactor-fetcher-layer` 提案（`docs/spectra/changes/refactor-fetcher-layer/proposal.md`），旨在消除 `src/github_profile/fetchers/` 內的重複抓取與過渡期協調層，為後續的 `generate-content-json` 建立乾淨且可重用的 fetcher 邊界。

目前狀態與相關既有決策：
- `src/github_profile/fetchers/atom.py` 同時提供 `fetch_latest_articles()` 與 `fetch_articles_by_paths()`，兩者皆各自呼叫 `_fetch_parsed_feed()`、`_parse_entry()` 與 `_resolve_cover_url()`。其中 `_fetch_parsed_feed()` 依循 `reject-incomplete-atom-feed / 1. 抽出 _fetch_parsed_feed() 共用並嚴格拒絕不完整 Feed` 決策，嚴格拒絕 `bozo`（非 `NonXMLContentType`）或缺少 `version` 的 Feed。
- `src/github_profile/fetchers/popular_articles.py` 與 `src/github_profile/models/popular_article_result.py` 實作「Atom 優先 + Algolia 補全」協調邏輯（引用 `algolia-api-integration / 將 unresolved 保留為明確結果而不假裝完整 Article` 與 `algolia-trust-boundary / Algolia transport 與 Atom client 分開注入`）。
- `src/github_profile/fetchers/popular.py` 與 `src/github_profile/fetchers/algolia.py` 已是單一職責的純來源 fetcher。
- `src/github_profile/models/article.py` 的 `Article.published` 為 UTC `date` 型別。

## Goals / Non-Goals

**Goals**:
- 將 `src/github_profile/fetchers/atom.py` 收斂為單一抓取入口 `fetch_atom_entries()` 與獨立公開的 `resolve_cover_url()`。
- 公開凍結資料類別 `ParsedAtomEntry`，保留完整 UTC naive `published_at: datetime` 供下游排序與去重使用，且不在抓取階段提前檢查文章封面。
- 移除過渡期的 `src/github_profile/fetchers/popular_articles.py`、`src/github_profile/models/popular_article_result.py` 及其匯出與測試，讓 `fetchers/` 只包含三個純來源 fetcher（`atom.py`、`popular.py`、`algolia.py`）。
- 完整保留既有 Atom 解析、編碼、`Content-Location`、`scheme` 分類、`FeedParseError` URL 遮罩、正有限 `timeout` 驗證、`canonical_path` 去重，以及封面 `HEAD`/`405` `GET`/`3xx` 重試契約。
- 明確記錄移除協調器後的過渡狀態與恢復路徑。

**Non-Goals**:
- 不修改 `src/github_profile/models/article.py` 中的 `Article.published` 欄位名稱與型別（維持 `published: date`）。
- 不修改 `src/github_profile/fetchers/popular.py`、`src/github_profile/fetchers/algolia.py`、`src/github_profile/models/popular_article.py` 及其測試（`fetch_popular_articles()` 預設 `limit=5` 維持不變）。
- 不實作 `generate-content-json` 的 `ContentDocument` 模型、協調流程、原子寫入或 CLI 入口。
- 不修改 `README.md`、不使用 Jinja2、不調整 GitHub Actions workflow。

## Decisions

### 1. 將 Atom 抓取收斂為 `fetch_atom_entries()` 與 `ParsedAtomEntry`
- **選擇**：在 `src/github_profile/fetchers/atom.py` 將 `_ParsedEntry` 更名並公開為凍結資料類別 `ParsedAtomEntry`（欄位：`title: str`、`url: HttpUrl`、`published_at: datetime`、`categories: list[str]`、`tags: list[str]`）。移除 `fetch_latest_articles()` 與 `fetch_articles_by_paths()`，改提供：
  - `fetch_atom_entries(feed_url: str = DEFAULT_ATOM_FEED_URL, *, client: httpx.Client | None = None, timeout: float = 10.0) -> dict[str, ParsedAtomEntry]`
- **行為契約**：
  - 呼叫前驗證 `timeout` 為正有限數值，否則拋出 `ValueError`。
  - 重用既有 `_fetch_parsed_feed()` 與 `_parse_entry()`，維持嚴格拒絕不完整 Feed、UTF-8 預設、`Content-Location` 解析、URL 遮罩與 `scheme` 分類。
  - 透過 `normalize_popular_path(urlsplit(str(entry.url)).path)` 取得鍵值；無法正規化的 entry 予以忽略並記錄 warning。
  - 同一個 canonical path 出現多次時，保留 `published_at` 較新者；時間完全相同時保留 Feed 中先出現者。
  - 回傳結果不提前執行封面檢查，由下游選出唯一需要輸出的文章後再統一呼叫 `resolve_cover_url()`。
- **替代方案**：
  - 保留 `fetch_latest_articles()` / `fetch_articles_by_paths()` 並新增第三個函式（已拒絕：目前功能未上線，保留雙軌只會增加維護與重複邏輯）。

### 2. 將 `_resolve_cover_url()` 提升為公開函式 `resolve_cover_url()`
- **選擇**：將 `_resolve_cover_url()` 更名為 `resolve_cover_url(article_url: str, *, client: httpx.Client, max_attempts: int = DEFAULT_COVER_MAX_ATTEMPTS) -> str` 並從 `github_profile.fetchers` 匯出。
- **理由**：讓下游 `generate-content-json` 在對 `latest` 與 `popular` 的 Atom 命中文章取聯集並去重後，每篇文章僅執行一次封面 `HEAD`/`GET` 驗證；封面驗證的所有既有契約（`2xx` 成功、`405` fallback 串流 `GET`、`404`/`410`/非 `429` `4xx` 立即 fallback、`3xx`/`429`/`5xx`/網路錯誤最多重試 3 次）維持不變。

### 3. 移除過渡期協調層 `popular_articles.py` 與 `popular_article_result.py`
- **選擇**：刪除 `src/github_profile/fetchers/popular_articles.py`、`src/github_profile/models/popular_article_result.py`、`tests/test_popular_articles.py` 與 `tests/test_popular_article_result_model.py`，並從 `src/github_profile/fetchers/__init__.py` 與 `src/github_profile/models/__init__.py` 移除對應匯出。
- **理由**：跨來源協調（Atom 優先 + Algolia 補全）不屬於純來源 fetcher 職責；移除後 `fetchers/` 的職責邊界清晰一致（單一來源 = 單一模組）。
- **與既有決策的關係**：既有 `algolia-api-integration / 將 unresolved 保留為明確結果而不假裝完整 Article` 的**語意原則**不會被推翻——`unresolved` 仍須明確保留而不可偽造完整 `Article`，只是實作責任從已刪除的 `popular_articles.py` 移交給後續 `generate-content-json` 的協調模組。
- **過渡狀態**：本變更完成後、直到 `generate-content-json` 實作完成前，專案**暫時沒有「Atom 優先 + Algolia 補全」的協調器**。此過渡狀態已確認可接受，因為功能尚未上線且無外部呼叫端。

## Implementation Contract

- **In Scope**：
  - `src/github_profile/fetchers/atom.py`：公開 `ParsedAtomEntry`、`fetch_atom_entries()`、`resolve_cover_url()`；移除 `fetch_latest_articles()`、`fetch_articles_by_paths()` 與私有 `_ParsedEntry`／`_resolve_cover_url` 名稱。
  - `src/github_profile/fetchers/__init__.py`：匯出 `ParsedAtomEntry`、`fetch_atom_entries`、`resolve_cover_url`；移除 `fetch_latest_articles`、`fetch_articles_by_paths`、`fetch_popular_article_results`。
  - `src/github_profile/models/__init__.py`：移除 `PopularArticleResult` 匯出。
  - 移除 `src/github_profile/fetchers/popular_articles.py`、`src/github_profile/models/popular_article_result.py`、`tests/test_popular_articles.py`、`tests/test_popular_article_result_model.py`。
  - 更新 `tests/test_atom_fetcher.py`，以 `fetch_atom_entries()` 與 `resolve_cover_url()` 驗證既有全部 Atom 與封面契約（含 `canonical_path` 去重、同時間保留先出現者、不提前觸發封面 HTTP 請求）。
- **Out of Scope**：
  - `src/github_profile/models/article.py`、`src/github_profile/models/popular_article.py`、`src/github_profile/fetchers/popular.py`、`src/github_profile/fetchers/algolia.py`。
  - `data/content.json` Schema、協調流程、原子寫入、CLI 入口與 README 生成。
- **Verification / Done Criteria**：
  - `uv run ruff check` 通過無錯誤。
  - `uv run ruff format --check` 通過無格式差異。
  - `uv run pytest` 全數通過。
  - 專案內無任何殘留匯入引用 `fetch_latest_articles`、`fetch_articles_by_paths`、`fetch_popular_article_results`、`popular_articles` 或 `PopularArticleResult`。
- **Failure Modes**：
  - `fetch_atom_entries()` 收到非有限或 `<= 0` 的 `timeout` 時，在發出 HTTP 請求前拋出 `ValueError`。
  - Feed 損毀、缺少 `version` 或發生非 `NonXMLContentType` 之 `bozo` 錯誤時，拋出遮罩後 URL 的 `FeedParseError`。
  - `resolve_cover_url()` 遇到無效 slug 或超過重試上限時，回傳 `FALLBACK_COVER_URL`。

## Risks / Trade-offs

- **[Risk] 過渡期間無「Atom 優先 + Algolia 補全」協調器** → 目前尚未上線且無外部呼叫端；後續緊接 `generate-content-json` 變更即會在新的協調層補回此功能。
- **[Risk] 移除既有測試檔導致測試數量下降** → `test_atom_fetcher.py` 會保留並改寫所有 Atom 解析、編碼、錯誤遮罩、canonical path 去重與封面驗證測試；`test_algolia_fetcher.py` 與 `test_popular_fetcher.py` 完全保留不動。
- **[Risk] `fetch_atom_entries()` 不保留 Feed 原始 `list` 順序以外的排序** → Python 3.7+ `dict` 保留插入順序，且每個 `ParsedAtomEntry` 均帶有完整 UTC naive `published_at: datetime`，下游可依需求排序與限制筆數。

## Migration Plan

1. 調整 `src/github_profile/fetchers/atom.py` 公開介面與內部整合，更新 `src/github_profile/fetchers/__init__.py`。
2. 移除 `src/github_profile/fetchers/popular_articles.py` 與 `src/github_profile/models/popular_article_result.py`，更新 `src/github_profile/models/__init__.py`。
3. 改寫 `tests/test_atom_fetcher.py` 並移除 `tests/test_popular_articles.py`、`tests/test_popular_article_result_model.py`。
4. 執行 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 驗證。

## Open Questions

無。所有設計邊界與欄位命名已於討論階段確認。

