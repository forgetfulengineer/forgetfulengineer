## Context

熱門文章 fetcher 會先將 API 的 `path` 正規化為 `/<segments>/`，再建構 `PopularArticle`。公開模型也可由其他呼叫端直接建構；目前模型僅移除頭尾空白並檢查非空，故直接輸入格式錯誤的路徑仍會通過。

本變更新增模型層的契約驗證，不改變 fetcher 負責正規化、模型負責驗證的模組邊界。模型既有的頭尾空白移除保留，驗證作用於移除空白後的值。

## Goals / Non-Goals

**Goals:**
- 讓每個成功建構的 `PopularArticle` 都持有 canonical `/<segments>/` 路徑。
- 以 Pydantic `ValidationError` 拒絕非 canonical 路徑。
- 保留既有外層空白移除與 `path`、`rank` 欄位介面。

**Non-Goals:**
- 不在模型內修補或正規化路徑。
- 不修改 fetcher、API 整理、排名、去重或錯誤處理。

## Decisions

### 在模型中驗證 canonical 路徑，但不正規化
**Supersedes**: strict-popular-path-validation / 不修改 `PopularArticle` Pydantic 模型、Ranking 邏輯或 `fetch_popular_articles` 的 API 錯誤處理。

直接建構公開模型也必須遵守 `PopularArticle.path` 的資料契約；只在 fetcher 驗證無法保護其他直接呼叫端。因此新增 after field validator，在既有 before validator 去除頭尾空白後，檢查格式並對無效值拋出 `ValueError`，由 Pydantic 轉成 `ValidationError`。

拒絕條件為：不以單一 `/` 開頭及結尾、長度不大於 2、包含 `//`、`?`、`#` 或任何空白字元，或以斜線切分後有空段、`.` 段、`..` 段。通過的字串原樣保留。

替代方案是將輸入補斜線、折疊重複斜線或移除 query／fragment；不採用，因為模型職責是驗證而非正規化，靜默改寫也會掩蓋呼叫端錯誤。

### 保留既有熱門文章整理行為
Fetcher 維持先呼叫 `normalize_popular_path` 再建立模型；其既有正規化結果符合模型契約。此修正不改 fetcher 的輸出排序與錯誤處理。

## Implementation Contract

- **Behavior:** 成功建構的 `PopularArticle` 其 `path` 必須為至少一個非空段組成的 `/<segments>/`；各段不可為 `.` 或 `..`。
- **Interface:** 保持公開欄位 `path: str` 與 `rank: int`。先執行既有外層空白移除，再驗證 canonical 格式。
- **Failure:** 違反路徑契約時 validator 拋出 `ValueError`，建構呼叫端收到 Pydantic `ValidationError`；不做路徑改寫。
- **Acceptance:** `tests/test_popular_article_model.py` 覆蓋有效 canonical 路徑與無效缺斜線、重複斜線、query、fragment、空白、遍歷段及根路徑；模型測試、ruff lint、ruff format check 與完整 pytest 通過。
- **Scope:** 修改 `src/github_profile/models/popular_article.py`、`tests/test_popular_article_model.py`，並更新 `fetch-popular-articles` delta spec。Fetcher 實作、API 行為、排名、儲存及 README 生成不在範圍內。

## Risks / Trade-offs

- [相容性] 直接建構時依賴非 canonical 路徑的呼叫端將收到驗證錯誤 → 這是公開資料契約的預期拒絕行為；正常 fetcher 輸入仍先正規化。
- [重複檢查] Fetcher 與模型都檢查路徑相關條件 → fetcher 負責轉換外部格式，模型負責保證自身不變量，兩者檢查責任不同。

