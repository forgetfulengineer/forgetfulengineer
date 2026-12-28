## Problem

`PopularArticleResult` 目前只分別驗證 `article`（`Article | None`）與 `metadata_source`（`Literal["atom", "algolia", "fallback"]`）的個別欄位型別，未檢查兩者之間的一致性。直接呼叫 `PopularArticleResult(...)` 或 `PopularArticleResult.from_popular_article(...)` 時，以下互相矛盾的解析狀態仍可成功建構：

- `metadata_source="fallback"` 但 `article` 為有效的 `Article` 實例。
- `metadata_source="atom"` 或 `metadata_source="algolia"` 但 `article=None`。

這違反既有決策（`algolia-api-integration / 將 unresolved 保留為明確結果而不假裝完整 Article`）所定義的狀態語意：已解析項目必須具備完整 `Article` 並標記 `atom` 或 `algolia`，未解析項目必須保留 `article=None` 並標記 `fallback`。

## Root Cause

`src/github_profile/models/popular_article_result.py` 的 `PopularArticleResult` 僅定義個別欄位型別約束，缺乏跨欄位的 model-level validation。由於 `from_popular_article()` 直接呼叫 `cls(...)`，兩個建構入口皆不會攔截矛盾的 `(article, metadata_source)` 組合。

## Proposed Solution

在 `PopularArticleResult` 加入 Pydantic model-level post-validation（`@model_validator(mode="after")`），直接於模型層強制驗證 `article` 與 `metadata_source` 必須描述同一個解析狀態：

- `metadata_source == "fallback"` 時，`article` 必須為 `None`；否則拋出 `ValueError`（由 Pydantic 包裝為 `ValidationError`）。
- `metadata_source in {"atom", "algolia"}` 時，`article` 必須不為 `None`；否則拋出 `ValueError`（由 Pydantic 包裝為 `ValidationError`）。

此解法直接消除模型未驗證跨欄位不變條件的根本原因。既有欄位名稱、型別及 `from_popular_article()` API 簽章皆維持不變；`src/github_profile/fetchers/popular_articles.py` 既有三種解析分支（`atom` + `Article`、`algolia` + `Article`、`fallback` + `None`）已符合該契約，無需修改協調器邏輯。

## Success Criteria

- `uv run pytest tests/test_popular_article_result_model.py` 通過，且驗證以下案例：
  - 有效組合皆可成功建立：`fallback` + `None`、`atom` + `Article`、`algolia` + `Article`。
  - 矛盾組合皆拋出 `ValidationError`：`fallback` + `Article`、`atom` + `None`、`algolia` + `None`（含直接建構與透過 `from_popular_article()` 建構）。
- `uv run pytest tests/test_popular_articles.py` 通過，確認 coordinator 既有三種解析結果皆能正常建立 `PopularArticleResult`。
- `uv run ruff check src/github_profile/models/popular_article_result.py tests/test_popular_article_result_model.py` 通過，無 lint 錯誤。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified:
    - `src/`: `src/github_profile/models/popular_article_result.py`
    - `tests/`: `tests/test_popular_article_result_model.py`
  - New: none
  - Removed: none
- Compatibility & Migration:
  - 相容性影響：既有合法建構與 coordinator 流程完全相容；僅有原本不合法的矛盾 `(article, metadata_source)` 建構呼叫會改為拋出 `ValidationError`。
  - 資料遷移：無須資料遷移。
  - 不修改封存的變更文件，也不修改 `docs/spectra/LANGUAGE.md`。
