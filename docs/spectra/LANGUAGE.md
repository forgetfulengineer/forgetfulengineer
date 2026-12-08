# Language Glossary for github-profile repository

| 關鍵詞 | 定義 | 備註 |
|--------|------|------|
| **Feed** | Atom / RSS 來源 URL，提供最新文章的 XML 列表。 | 由 GitHub Actions 中的爬蟲取得。 |
| **Article** | 從 Feed 解析並正規化後的單一文章物件，包含 `title`, `url`, `cover`, `published`（UTC `date`）以及選填的 `categories`, `tags` 欄位。 | 以 Pydantic 模型驗證，不含 `updated`、`summary`、`author`。 |
| **JSON** | 儲存於 `data/`（或根目錄）之結構化檔案，作為 Source‑of‑Truth。 | 只在驗證成功時寫入，失敗時不覆蓋。 |
| **Profile** | 最終生成的 GitHub README 內容，從 JSON 渲染而來。 | 由 Jinja2 模板產出，完全自動化。 |
| **README.md** | 專案的 GitHub Profile 檔案，僅包含 Profile 渲染結果，無手動說明。 | 由程式在 CI 執行時覆寫。 |
| **fetch‑latest‑articles** | 核心功能：抓取 Atom Feed、解析為 `Article`、正規化與驗證，並依 `published` 降冪排序回傳最新 5 篇。 | 僅負責抓取與解析，不含 JSON 寫入、README 渲染或 Git 操作。 |

本檔案供 Spectra 討論與決策時使用，確保所有成員對關鍵術語有一致理解。