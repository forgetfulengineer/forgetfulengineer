## Why

目前專案已完成 `fetch-latest-articles` 初版實作，但下游 Profile README 產生流程需要每篇文章具備經存在性驗證的主圖 `cover`，且文章呈現僅需顯示發布日期 `published`（`YYYY-MM-DD`）。本次調整補充封面推導、最多 3 次重試驗證與 Fallback 機制，並將 `published` 收斂為 UTC `date`，使資料輸出更貼合後續管線與頁面呈現需求。

## What Changes

- 於根目錄專案設定納入 `httpx`、`feedparser`、`pydantic` Runtime 依賴，並同步鎖檔（承接 `project-foundation` 留待業務提案時導入之規劃）。
- 調整統一的 `Article` Pydantic 資料模型：必要欄位包含 `title`、`url`、`cover`、`published`（UTC `date`），選填欄位為 `categories`、`tags`（不含 `updated`、`summary`、`author`）。
- 擴充 Atom Feed Fetcher：透過 `httpx` 取得 Feed 並以 `feedparser` 解析，依 `category.scheme` 區分 `categories` 與 `tags`（忽略未預期或缺失 `scheme`）、內部以完整 UTC `datetime` 排序與去重後取最新 5 篇，再針對此 5 篇推導主圖 `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` 並驗證可載入性（暫時性錯誤最多重試 3 次，失敗或不存在則 fallback 至 `https://forgetfulengineer.github.io/img/og_image.png`）。
- 補充與更新 Pytest 單元測試與 Atom Feed Fixture，透過 Mock 隔離外部網路請求，驗證正常、封面驗證與異常情境。

## Capabilities

### New Capabilities

- `fetch-latest-articles`: 從指定 Atom Feed 取得、解析、正規化、驗證、去重、排序取最新 5 篇，並解析與驗證文章 `cover` 主圖後回傳 `Article` 資料。

### Modified Capabilities

## Impact

- **根目錄設定檔（修改）**：`pyproject.toml`、`uv.lock`（納入 `httpx`、`feedparser`、`pydantic` 依賴）。
- **`src/`（修改）**：`src/github_profile/models/article.py`、`src/github_profile/fetchers/atom.py`（及對應套件 `__init__.py`）。
- **`tests/`（修改）**：`tests/test_article_model.py`、`tests/test_atom_fetcher.py`、`tests/fixtures/atom_sample.xml`。
- **相容性、風險與資料遷移**：不修改既有 `github_profile.main()` 入口點，無既有 JSON 資料遷移需求；`Article` 新增必填 `cover` 與 `published` 型別調整為 `date`（對本變更內之模型與測試同步更新）。主要風險為封面圖片 HTTP 檢查增加請求次數與外部暫時性失敗，透過僅檢查排序後前 5 篇、404/410 不重試與暫時性錯誤最多重試 3 次後 fallback 降低風險。
