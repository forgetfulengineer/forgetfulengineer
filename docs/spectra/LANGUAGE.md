# Language Glossary for github-profile repository

| 關鍵詞 | 定義 | 備註 |
|--------|------|------|
| **Feed** | Atom / RSS 來源 URL，提供最新文章的 XML 列表。 | 由 GitHub Actions 中的爬蟲取得。 |
| **Article** | 從 Feed 解析並正規化後的單一文章物件，包含 `title`, `url`, `cover`, `published`（UTC `date`）以及選填的 `categories`, `tags` 欄位。 | 以 Pydantic 模型驗證，不含 `updated`、`summary`、`author`。 |
| **JSON** | 儲存於 `data/`（或根目錄）之結構化檔案，作為 Source‑of‑Truth。 | 只在驗證成功時寫入，失敗時不覆蓋。 |
| **Profile** | 最終生成的 GitHub README 內容，從 JSON 渲染而來。 | 由 Jinja2 模板產出，完全自動化。 |
| **README.md** | 專案的 GitHub Profile 檔案，僅包含 Profile 渲染結果，無手動說明。 | 由程式在 CI 執行時覆寫。 |
| **ParsedAtomEntry** | 從 Atom Feed 解析並驗證後的單一文章快照物件，包含 `title`, `url`, `published_at`（UTC naive `datetime`）, `categories`, `tags`。 | 凍結資料類別，不含 `cover`，用於下游排序與去重。 |
| **fetch_atom_entries** | 核心功能：抓取完整 Atom Feed、解析為 `ParsedAtomEntry` 並以 canonical path 去重（重複時取最新 `published_at`），回傳 `dict[str, ParsedAtomEntry]`。 | 對應 spec capability `fetch-latest-articles`；不排序、不限筆數、不提前檢查封面，封面檢查由公開的 `resolve_cover_url()` 獨立負責。 |
| **Popular API** | 基於 Google Analytics Data API (GA4) 建立的無伺服器 REST API，部署於 Netlify Functions (v2)，提供 `month` 與 `allTime` 熱門文章路徑及 `pageviews`。 | 僅提供路徑與瀏覽數，不含完整文章 Metadata。 |
| **PopularArticle** | 從 Popular API 的 `data.month` 解析並正規化後的單一熱門文章物件，僅包含 `path`（統一為 `/<segments>/`）與 `rank`（從 `1` 開始的連續排名）。 | 以 Pydantic 模型驗證，不含 `pageviews` 與 `allTime`。 |
| **fetch-popular-articles** | 核心功能：呼叫 Popular API、擷取 `data.month`、正規化並去重文章 `path`，依原始順序回傳前 5 篇 `PopularArticle`。 | 僅負責 API 資料整理，不含後續 Algolia Metadata 補全、JSON 寫入或 README 渲染。 |

本檔案供 Spectra 討論與決策時使用，確保所有成員對關鍵術語有一致理解。