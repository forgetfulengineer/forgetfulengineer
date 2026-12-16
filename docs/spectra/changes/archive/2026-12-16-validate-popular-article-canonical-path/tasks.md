## 1. 實作與驗證

- [x] 1.1 完成 Validate PopularArticle data model：在模型中驗證 canonical 路徑，但不正規化；於 `src/github_profile/models/popular_article.py` 保留既有頭尾空白處理，拒絕非 canonical `/<segments>/`，並在 `tests/test_popular_article_model.py` 覆蓋有效路徑及缺少斜線、重複斜線、query、fragment、空白、`.`／`..` 段與根路徑。保留既有熱門文章整理行為，fetcher 仍先正規化再建構模型；驗證方式：模型參數化測試通過，且 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 通過。
