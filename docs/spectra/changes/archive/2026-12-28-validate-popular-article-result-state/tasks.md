## 1. 模型跨欄位驗證實作

- [x] 1.1 在修改目標 `src/github_profile/models/popular_article_result.py` 的 `PopularArticleResult` 加入跨欄位驗證（決策 `1. 使用 @model_validator(mode="after") 強制跨欄位一致性`），對應需求 `Enrich monthly popular articles from Atom before Algolia`：確保 `metadata_source == "fallback"` 時 `article` 必須為 `None`、`metadata_source` 為 `"atom"` 或 `"algolia"` 時 `article` 必須不為 `None`，矛盾狀態須拋出 `ValueError`（由 Pydantic 包裝為 `ValidationError`），同時保留既有欄位名稱、型別與 `from_popular_article()` API；驗證目標：執行 `uv run pytest tests/test_popular_article_result_model.py` 與人工檢視 `PopularArticleResult` 公開介面不變。

## 2. 契約測試與回歸驗證

- [x] 2.1 [after: 1.1] 在修改目標 `tests/test_popular_article_result_model.py` 補齊 `PopularArticleResult` 跨欄位一致性測試（包含直接建構與透過 `from_popular_article()` 建構），對應需求 `Enrich monthly popular articles from Atom before Algolia`：驗證 `fallback` + `None`、`atom` + `Article`、`algolia` + `Article` 皆可成功建立，且 `fallback` + `Article`、`atom` + `None`、`algolia` + `None` 皆拋出 `ValidationError`；驗證目標：執行 `uv run pytest tests/test_popular_article_result_model.py` 全數通過。
- [x] 2.2 [after: 2.1] 執行相關回歸測試與靜態檢查，確認 coordinator 既有三種解析結果（`atom`、`algolia`、`fallback`）皆能正常建立 `PopularArticleResult` 且無 lint 問題；驗證目標：執行 `uv run pytest tests/test_popular_articles.py tests/test_popular_article_result_model.py` 與 `uv run ruff check src/github_profile/models/popular_article_result.py tests/test_popular_article_result_model.py` 皆退出碼為 0。
