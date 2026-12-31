## 1. 重構 Atom Fetcher 介面

- [x] 1.1 修改 `src/github_profile/fetchers/atom.py`，將 `_ParsedEntry` 公開為凍結資料類別 `ParsedAtomEntry`，並以 `fetch_atom_entries()` 取代 `fetch_latest_articles()` 與 `fetch_articles_by_paths()`：實作 `1. 將 Atom 抓取收斂為 fetch_atom_entries() 與 ParsedAtomEntry`，保留 `Fetch Atom feed over HTTP`、`Reject non-finite latest Atom fetch timeout before requests` 與 `Deduplicate Atom entries into canonical path map` 契約（單次抓取且不提前檢查封面、回傳 canonical path map、同 path 取最新 `published_at`、相同時間保留先出現者、跳過無法正規化之路徑）；同時將 `_resolve_cover_url()` 提升為公開函式 `resolve_cover_url()`（對應 `2. 將 _resolve_cover_url() 提升為公開函式 resolve_cover_url()` 與 `Resolve and verify article cover image`）。驗證：`uv run ruff check src/github_profile/fetchers/atom.py` 與 `uv run pytest tests/test_atom_fetcher.py`（待 2.1 更新後通過）。
- [x] 1.2 [after: 1.1] 修改 `src/github_profile/fetchers/__init__.py`，匯出 `ParsedAtomEntry`、`fetch_atom_entries` 與 `resolve_cover_url`，並移除 `fetch_latest_articles`、`fetch_articles_by_paths` 與 `fetch_popular_article_results`。驗證：`uv run python -c "from github_profile.fetchers import ParsedAtomEntry, fetch_atom_entries, resolve_cover_url"` 成功，且 `uv run ruff check src/github_profile/fetchers/__init__.py` 通過。

## 2. 更新 Atom Fetcher 測試

- [x] 2.1 [after: 1.1, 1.2] 修改 `tests/test_atom_fetcher.py`，改以 `fetch_atom_entries()` 與 `resolve_cover_url()` 驗證既有全部契約：`Fetch Atom feed over HTTP`、`Deduplicate Atom entries into canonical path map`（含確認單次 GET 且零封面請求、亞秒精度、RFC 2822 fallback、canonical path 去重、同時間保留先出現者與跳過根路徑）、`Resolve and verify article cover image` 與 `Reject non-finite latest Atom fetch timeout before requests`，並移除對 `Sort, deduplicate, and limit latest articles`、`fetch_latest_articles`、`fetch_articles_by_paths` 的舊呼叫。驗證：`uv run pytest tests/test_atom_fetcher.py` 全數通過。

## 3. 移除過渡期協調層

- [x] 3.1 [after: 1.2] 依 `3. 移除過渡期協調層 popular_articles.py 與 popular_article_result.py`，刪除 `src/github_profile/fetchers/popular_articles.py`、`src/github_profile/models/popular_article_result.py`、`tests/test_popular_articles.py`、`tests/test_popular_article_result_model.py`，並修改 `src/github_profile/models/__init__.py` 移除 `PopularArticleResult` 匯出（移除 `Enrich monthly popular articles from Atom before Algolia`、`Validate popular article resolution timeout before requests` 與 `Canonicalize Atom Feed paths and select newest duplicate` 舊介面；此階段專案暫時沒有 Atom 優先 + Algolia 補全協調器，待 `generate-content-json` 補回）。驗證：專案內搜尋無殘留匯入引用 `popular_articles`、`PopularArticleResult`、`fetch_popular_article_results`、`fetch_latest_articles` 或 `fetch_articles_by_paths`。

## 4. 全域一致性與品質驗證

- [x] 4.1 [after: 2.1, 3.1] 確認符合 `4. 維持 Article.published（date）與其餘純 fetcher 不變`（`src/github_profile/models/article.py`、`src/github_profile/models/popular_article.py`、`src/github_profile/fetchers/popular.py`、`src/github_profile/fetchers/algolia.py` 皆未變更），並執行完整靜態檢查與測試。驗證：`git status` 確認僅異動本變更範圍檔案，且 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 全數通過。

