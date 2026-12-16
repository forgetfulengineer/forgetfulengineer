## Problem

直接建構公開模型 `PopularArticle` 時，`path` 目前只做頭尾空白移除與非空檢查，因此非 canonical 路徑也可能被接受。這使模型輸出不一定符合熱門文章資料契約所定義的 `/<segments>/` 格式。

## Root Cause

`src/github_profile/models/popular_article.py` 的 `path` 欄位只有 `min_length=1`，其 before validator 只呼叫 `strip()`，沒有驗證斜線邊界、空路徑段、query、fragment 或遍歷段。

## Proposed Solution

在模型完成既有頭尾空白處理後，驗證路徑符合 canonical `/<segments>/` 格式。模型只驗證，不負責正規化或改寫輸入；fetcher 繼續負責將外部 API 路徑正規化後再建構模型。無效路徑由 validator 拋出 `ValueError`，使 Pydantic 回報 `ValidationError`。

這項變更將擴充舊 change `strict-popular-path-validation` 的範圍：它當時排除模型修改是該 change 的範圍限制，並非永久禁止；此 change 將在設計文件記錄該調整。

## Non-Goals (optional)

- 不改動 fetcher 的路徑正規化行為，也不新增 models 對 fetchers 的依賴。
- 不修改 rank、熱門文章排序、去重、API 呼叫或錯誤處理。
- 不靜默修補不符合 canonical 格式的模型輸入。

## Success Criteria

- `tests/test_popular_article_model.py` 驗證缺少開頭或結尾斜線、重複斜線、query、fragment、`.`／`..` 路徑段及根路徑 `/` 皆使模型建構拋出 `ValidationError`。
- 有效 canonical 路徑仍可建構，且既有頭尾空白移除行為不變。
- `uv run ruff check`、`uv run ruff format --check` 與 `uv run pytest` 通過。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified: `src/github_profile/models/popular_article.py`
  - Modified: `tests/test_popular_article_model.py`
