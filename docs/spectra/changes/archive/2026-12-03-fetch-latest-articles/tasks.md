## 1. 專案依賴與套件結構

- [x] 1.1 導入 Runtime 依賴與模組分層結構：修改 `pyproject.toml` 與 `uv.lock` 加入 `httpx`、`feedparser`、`pydantic`，確保環境可正常解析與匯入上述套件；驗證：`uv sync --locked` 與 `uv run python -c "import httpx, feedparser, pydantic"` 皆回傳 Exit Code 0。（預估 15 分鐘）

## 2. Article 資料模型與正規化

- [x] 2.1 [after: 1.1] Normalize and validate Article data model（精簡 `Article` 模型與 UTC Naive 日期正規化）：新增 `src/github_profile/models/__init__.py` 與 `src/github_profile/models/article.py`，定義必要欄位 `title`、`url`、`published`（UTC naive `datetime`）與選填欄位 `categories`、`tags`（不含 `updated`、`summary`、`author`）；驗證：新增 `tests/test_article_model.py` 並執行 `uv run pytest tests/test_article_model.py` 全數通過。（預估 30 分鐘）

## 3. Atom Feed Fetcher 與分類／排序邏輯

- [x] 3.1 [after: 2.1] Fetch Atom feed over HTTP（可注入 `httpx.Client` 與明確錯誤傳遞策略）：新增 `src/github_profile/fetchers/__init__.py` 與 `src/github_profile/fetchers/atom.py`，實作以 `httpx`（支援可選注入 `httpx.Client`）取得 `https://forgetfulengineer.github.io/atom.xml` 並以 `feedparser` 解析，於 HTTP 錯誤、Timeout、連線失敗或無效 Feed 時拋出明確例外；驗證：`tests/test_atom_fetcher.py` 對應錯誤處理測試通過。（預估 45 分鐘）
- [x] 3.2 [after: 3.1] Classify categories and tags by Atom category scheme（依 `category.scheme` 路徑分類並忽略未預期值）：於 `src/github_profile/fetchers/atom.py`（修改）依 `category.scheme` 路徑含 `/categories/` 或 `/tags/` 區分並去重，直接忽略缺失或未預期 `scheme` 之分類；驗證：`tests/test_atom_fetcher.py` 分類與忽略案例通過。（預估 30 分鐘）
- [x] 3.3 [after: 3.1] Sort, deduplicate, and limit latest articles：於 `src/github_profile/fetchers/atom.py`（修改）排除缺少必要欄位或無法解析 `published` 之 Entry（不以 `updated` 或目前時間補值）、依標準化 `url` 去重、依 UTC naive `published` 降冪排序並回傳最多 5 篇 `Article`；驗證：`tests/test_atom_fetcher.py` 排序、去重與限量 5 篇案例通過。（預估 30 分鐘）

## 4. 測試 Fixture 與品質驗證

- [x] 4.1 [after: 3.2, 3.3] 新增 Atom Feed 測試 Fixture 與完整 Mock 單元測試（新增 `tests/fixtures/atom_sample.xml` 與完善 `tests/test_atom_fetcher.py`），確保不依賴真實網路即可覆蓋正常解析、跨時區日期、`published` 與 `updated` 區分、缺漏欄位、重複文章、分類區分及 HTTP/Timeout/連線/無效 Feed 錯誤；驗證：`uv run pytest` 全數通過。（預估 45 分鐘）
- [x] 4.2 [after: 4.1] 執行全專案鎖檔、Lint、Format 與測試檢查：執行 `uv sync --locked`、`uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest`，確認所有檢查皆回傳 Exit Code 0。（預估 15 分鐘）

## 5. 需求調整：Article 封面驗證與 published 日期化

- [x] 5.1 [after: 4.2] 更新 `Article` 模型支援必填 `cover` 與 UTC `date`（精簡 `Article` 模型與 UTC `date` 日期正規化）：修改 `src/github_profile/models/article.py` 新增必填 `cover: HttpUrl` 並將 `published` 調整為 `datetime.date`（含跨時區先轉 UTC 再取日期之驗證器），同步更新 `tests/test_article_model.py`；驗證：`uv run pytest tests/test_article_model.py` 全數通過。（預估 25 分鐘）
- [x] 5.2 [after: 5.1] Resolve and verify article cover image（排序後驗證文章封面與有限重試 Fallback）：修改 `src/github_profile/fetchers/atom.py` 維持內部以完整 UTC `datetime` 排序與去重，截斷為前 5 篇後推導 `https://forgetfulengineer.github.io/gallery/covers/<slug>.webp` 並以 `HEAD`（`405` 轉串流 `GET`）驗證可載入性，對暫時性錯誤最多嘗試 3 次、`404`/`410` 或空 `slug` 直接 fallback 至 `https://forgetfulengineer.github.io/img/og_image.png`；驗證：`tests/test_atom_fetcher.py` 封面驗證與排序案例通過。（預估 40 分鐘）
- [x] 5.3 [after: 5.2] 更新 `tests/test_atom_fetcher.py` 與 `tests/fixtures/atom_sample.xml` 覆蓋 `cover` 驗證（`HEAD` 200、`405` 轉 `GET`、`404` 不重試 fallback、暫時性錯誤重試 3 次成功與 3 次失敗 fallback）及跨時區 `published` 日期化；驗證：`uv run pytest` 全數通過。（預估 30 分鐘）
- [x] 5.4 [after: 5.3] 執行全專案鎖檔、Lint、Format、測試與規格覆蓋檢查：執行 `uv sync --locked`、`uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 與 `spectra coverage fetch-latest-articles --json`，確認皆回傳 Exit Code 0 且無遺漏情境。（預估 15 分鐘）
