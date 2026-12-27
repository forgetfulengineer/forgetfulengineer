## Context

`src/github_profile/models/popular_article_result.py` 定義的 `PopularArticleResult` 是熱門文章 metadata 解析流程（Atom → Algolia → fallback）的輸出契約，由 `src/github_profile/fetchers/popular_articles.py` 的 `fetch_popular_article_results()` 透過 `PopularArticleResult.from_popular_article()` 建立。

目前 `PopularArticleResult` 僅驗證各欄位型別，未驗證 `article` 與 `metadata_source` 之間的狀態一致性。根據既有決策 `algolia-api-integration / 將 unresolved 保留為明確結果而不假裝完整 Article`，`atom`／`algolia` 代表已解析的完整 `Article`，`fallback` 代表未解析（`article=None`）。

`src/github_profile/fetchers/popular_articles.py` 的三條執行分支已經滿足此不變條件，因此本變更僅需補強模型驗證、規格與單元測試。

## Goals / Non-Goals

**Goals:**

- 在 `PopularArticleResult` 模型層強制執行 `article` 與 `metadata_source` 的跨欄位狀態一致性。
- 保留既有欄位名稱、型別、`from_popular_article()` 簽章，以及 `fetch_popular_article_results()` 的執行行為。
- 同步更新現行規格 `docs/spectra/specs/fetch-popular-articles/spec.md` 的 `Enrich monthly popular articles from Atom before Algolia` 需求（透過 delta spec 於 archive 時套用）。
- 補齊直接建構與透過 `from_popular_article()` 建構的矛盾狀態拒絕測試。

**Non-Goals:**

- 不修改 `PopularArticleResult` 的欄位名稱、欄位型別、`from_popular_article()` API 或改用 discriminated union。
- 不新增 `validate_assignment=True`（與 `PopularArticle` 維持一致，本次聚焦建構期驗證）。
- 不修改 `src/github_profile/fetchers/popular_articles.py` 的解析邏輯或外部 API 呼叫流程。
- 不修改封存的變更文件，也不修改 `docs/spectra/LANGUAGE.md`。

## Decisions

### 1. 使用 `@model_validator(mode="after")` 強制跨欄位一致性

- **選擇**：在 `PopularArticleResult` 新增 `@model_validator(mode="after")` 方法（例如 `_validate_metadata_source_consistency`），檢查：
  - 若 `self.metadata_source == "fallback"` 且 `self.article is not None`，拋出 `ValueError`。
  - 若 `self.metadata_source in {"atom", "algolia"}` 且 `self.article is None`，拋出 `ValueError`。
  - 其餘情況回傳 `self`。
- **理由**：
  1. Pydantic 會將 `model_validator` 拋出的 `ValueError` 自動包裝為 `ValidationError`，與 `src/github_profile/models/popular_article.py` 的 `field_validator` 錯誤語意一致。
  2. `from_popular_article()` 直接呼叫 `cls(...)`，因此單一 validator 即同時覆蓋所有建構入口。
  3. 完全保留既有類別介面、序列化格式與型別註記，對既有呼叫端零破壞。
- **替代方案**：
  - 改為 discriminated union（`AtomResult | AlgoliaResult | FallbackResult`）：會改變公開型別結構與 `PopularArticleResult(...)` / `from_popular_article()` 建構方式，違反最小變更與 API 相容目標，故不採用。
  - 僅在 `from_popular_article()` 檢查：直接呼叫 `PopularArticleResult(...)` 仍可建立矛盾狀態，無法根本解決問題，故不採用。

## Implementation Contract

- **Behavior**：
  - `PopularArticleResult` 僅接受三種一致的狀態組合：
    - `metadata_source == "atom"` 且 `article` 為有效 `Article`
    - `metadata_source == "algolia"` 且 `article` 為有效 `Article`
    - `metadata_source == "fallback"` 且 `article is None`
  - 任何矛盾組合（`fallback` 搭配非 `None` 的 `Article`，或 `atom`／`algolia` 搭配 `article=None`），無論透過直接建構或 `PopularArticleResult.from_popular_article()` 建立，皆必須拋出 Pydantic `ValidationError`。
- **Interface / data shape**：
  - 保留 `PopularArticleResult` 既有欄位：`path: str`（`min_length=1`）、`rank: int`（`ge=1`）、`article: Article | None`、`metadata_source: Literal["atom", "algolia", "fallback"]`。
  - 保留 `PopularArticleResult.from_popular_article(cls, popular: PopularArticle, *, article: Article | None, metadata_source: Literal["atom", "algolia", "fallback"]) -> PopularArticleResult` 簽章與回傳型別。
- **Failure modes**：
  - 矛盾的 `(article, metadata_source)` 組合會以清楚的錯誤訊息觸發 `ValidationError`，不會靜默覆寫 `article` 或改寫 `metadata_source`。
  - `src/github_profile/models/popular_article_result.py` 維持純模型層職責，不含任何 HTTP 或檔案 I/O。
- **Acceptance criteria**：
  - `uv run pytest tests/test_popular_article_result_model.py` 通過，涵蓋所有有效組合與矛盾組合（直接建構與 `from_popular_article()`）。
  - `uv run pytest tests/test_popular_articles.py` 通過，確認 coordinator 三條既有分支皆正常運作。
  - `uv run ruff check src/github_profile/models/popular_article_result.py tests/test_popular_article_result_model.py` 通過。
- **Scope boundaries**：
  - In scope：`PopularArticleResult` 的跨欄位 model validator、`tests/test_popular_article_result_model.py` 的契約測試、`fetch-popular-articles` 規格的狀態一致性條款。
  - Out of scope：coordinator 流程改動、`validate_assignment`、`LANGUAGE.md` 術語增補、封存變更文件修改。

## Risks / Trade-offs

- [若有外部呼叫端或測試原本依賴矛盾狀態（例如 `metadata_source="fallback"` 卻傳入 mock `Article`）] → 建構時會改為拋出 `ValidationError`。目前經盤點 `src/github_profile/fetchers/popular_articles.py` 與 `tests/test_popular_article_result_model.py` 皆無此用法，且於驗證步驟執行 `tests/test_popular_articles.py` 確認。
- [未啟用 `validate_assignment=True`，實例化後直接賦值修改欄位仍不會重新驗證] → 維持與 `PopularArticle` 一致的最小修改範圍，若未來有可變物件需求再另行提案。
