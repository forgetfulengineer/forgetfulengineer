## Why

Popular API 只提供熱門文章 Path；Atom Feed 與 Algolia Search API 才能提供供熱門文章使用的完整 Metadata。現有 repository 尚無整份 Atom Feed 的熱門 Path 查找，也無 Algolia client，因此熱門文章 Metadata 無法在目前 fetcher 層完成。此 change 僅提供 Atom／Algolia Metadata 整合，並讓 API key 從任何執行環境傳入的同名環境變數取得。

## What Changes

- 新增 Algolia Search API Multi-Queries fetcher，使用既有 HTTPX，只查詢完整 Atom Feed 未命中的熱門文章。
- 新增 Atom／Algolia Metadata 整合流程，先用 Atom Metadata，再以 slug query 搜尋 Algolia，並以 slug 與 permalink Path 精確驗證 hit。
- 將 Metadata 正規化為既有 Article 欄位；Algolia Unix 秒級 date 轉為現有 UTC date，不變更 Article model。
- 對未解析文章保留 path、rank 與 fallback 狀態，供下游呼叫者決定發布行為。
- 從 process environment 讀取 ALGOLIA_SEARCH_API_KEY；本機 .env 僅由 uv 注入環境，未來 GitHub Actions 可映射 repository secret 至同名變數。
- 不改 Algolia Index，不新增 Algolia SDK，不處理 JSON / README 發布。

## Capabilities

### New Capabilities

### Modified Capabilities

- `fetch-popular-articles`: 增加 Atom / Algolia Metadata 整合、精確 hit 驗證、未解析結果標示與執行環境 API key 契約；維持 Popular API Path 與排名輸出行為。

## Impact

- `src/github_profile/fetchers/algolia.py`（預估新增）：HTTPX Multi-Queries request、response schema 與 hit 驗證。
- `src/github_profile/fetchers/atom.py`（預估修改）：新增依熱門 Path 查找完整 Atom Feed Metadata 的能力，保留既有最新文章契約。
- `src/github_profile/fetchers/popular_articles.py`（預估新增）：跨 Atom、Popular API、Algolia 協調與回傳熱門結果。
- `src/github_profile/models/`（預估修改）：新增熱門 resolution result model；Article 欄位與 published UTC date 驗證不變。
- `tests/`（預估新增／修改）：覆蓋完整 Feed 命中、API key environment、Multi-Queries batching、精確比對、正規化與錯誤分類。
- `.github/workflows/`、`data/`、`templates/`、`pyproject.toml`、`uv.lock`：本 change 不修改；不建立 workflow、storage、README generator 或 pipeline。

