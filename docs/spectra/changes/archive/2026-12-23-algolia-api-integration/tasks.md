
## 1. Atom Metadata

- [x] 1.1 [以 Atom 完整 Feed Metadata 優先並新增熱門文章協調器] 實作 Enrich monthly popular articles from Atom before Algolia：新增依熱門 Path 查找完整 Feed metadata 的能力，只為命中熱門 Path 建立 Article；修改 src/github_profile/fetchers/atom.py 與 tests/test_atom_fetcher.py。驗證：MockTransport cases 證明 latest five 之外的 Feed article 仍可命中、Path 大小寫保留，且 cover 只對熱門命中項目解析。（估計 1 小時）

## 2. Algolia Search

- [x] 2.1 [使用 Multi-Queries 搜尋 slug 並以 slug 與 Path 驗證 identity] 實作 Search Algolia with bounded Multi-Queries batches、API key 從 process environment 讀取：新增 src/github_profile/fetchers/algolia.py 的 request / response mapping、slug-only query、每批最多 50 operations；新增 tests/test_algolia_fetcher.py。驗證：MockTransport 斷言 endpoint、headers、params、empty input、50+1 batching；環境變數缺失時 request 次數為 0。（估計 1 小時）
- [x] 2.2 [after: 2.1] [沿用 HTTPX 與 Pydantic，不增加整合依賴] 實作 Classify Algolia transport and response failures：timeout、三次總嘗試、Retry-After 及 transient / auth / overall-schema 錯誤分類；修改 tests/test_algolia_fetcher.py。驗證：connection / timeout / 429 / 5xx 有限重試，401 / 403 不重試，耗盡時拋出 integration error。（估計 1 小時）
- [x] 2.3 [after: 2.1] [Article 日期、cover 與欄位沿用現有契約] 實作 Accept only a unique exact Algolia record match 與 Normalize Algolia metadata using the Article contract：唯一 exact hit 驗證與 Article normalization；修改 tests/test_algolia_fetcher.py。驗證：slug + case-sensitive permalink Path 皆符合且唯一才接受；title entity decode、categories / tags defaults、relative / absolute cover、Unix seconds UTC date 正確；zero / multiple / invalid hit 不產生 Article。（估計 1 小時）

## 3. 熱門結果整合

- [x] 3.1 [after: 1.1] [將 unresolved 保留為明確結果而不假裝完整 Article] 新增熱門 resolution result Pydantic model，含 path、rank、Article optional 與 metadata_source；新增 model tests。驗證：atom / algolia / fallback source 可驗證，unresolved 保留 path / rank 且 article 為 None，不含 pageviews。（估計 0.5 小時）
- [x] 3.2 [after: 1.1, 2.2, 2.3, 3.1] [以 Atom 完整 Feed Metadata 優先並新增熱門文章協調器] 新增熱門 metadata coordinator 與 fetcher exports；保序解析、Atom-first、只為 Atom miss 批次查 Algolia，單篇 unresolved 不阻擋其他項目。驗證：新增 tests/test_popular_articles.py 覆蓋 Atom hit 不查 Algolia、Algolia resolution、path/rank 保留及單筆失敗隔離。（估計 1 小時）

## 4. 專案檢查

- [x] 4.1 [after: 1.1, 2.1, 2.2, 2.3, 3.1, 3.2] [API key 從 process environment 讀取] 執行 uv run ruff check、uv run ruff format --check 與 uv run pytest，修正本 change 引入的失敗。驗證：三項命令通過；測試證明任意 runtime environment 注入的 ALGOLIA_SEARCH_API_KEY 可用，fetcher 不直接讀 .env，Article.published 仍為 UTC date。（估計 1 小時）
- [x] 2.4 [after: 2.1, 2.2] 修正 Algolia Multi-Queries operation body，將 hitsPerPage、restrictSearchableAttributes 與 attributesToRetrieve 放在各 request object 頂層；修改 MockTransport assertions 並以正式 Popular API → Atom → Algolia 流程做 live verification。驗證：request JSON 符合 Algolia REST shape，live run 回傳 5 個依 rank 排列且 Article 欄位完整的熱門結果。

