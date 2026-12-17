## Context

`normalize_popular_path()` 會先移除輸入整體首尾空白，再從 URL path 解碼並建立 canonical segments。它目前拒絕空路徑與 traversal segments，但解碼後含空白的 segment 仍可能通過；建立 `PopularArticle` 時模型會拒絕該值，導致單筆資料使整次擷取失敗。Fetch loop 已在正規化回傳無效時記錄 warning 並略過項目，排名依已接受文章數量連續產生。

## Goals / Non-Goals

**Goals:**

- 在建立 `PopularArticle` 前拒絕解碼後含任一 whitespace 字元的 path segment。
- 維持輸入整體首尾空白裁切、query/fragment 剝除、既有 warning、略過、去重及連續排名行為。

**Non-Goals:**

- 不更改 `PopularArticle` 模型驗證。
- 不調整其他 path 規則、Popular API 解析或輸出排序。

## Decisions

### 在正規化器的解碼 segments 階段拒絕空白

在已解碼的 path segments 上檢查每個字元的 `str.isspace()`；任一 segment 命中即回傳無效。這讓無效資料沿用 fetch loop 既有的 warning 與 skip 路徑，避免模型驗證例外中止整批擷取。檢查位置在 query 和 fragment 剝除後，因此其內容中的空白不影響 path 有效性。

替代方案是擴大 `PopularArticle` 模型契約或捕捉模型驗證例外；兩者會把 API path 的過濾責任移出正規化器，或改變共用模型行為，超出本次範圍。

### 保留既有熱門文章整理行為

決策依據：`validate-popular-article-canonical-path` / `保留既有熱門文章整理行為` 記錄 fetcher 應先呼叫 `normalize_popular_path` 再建立模型，並維持輸出排序與錯誤處理。本變更延續此流程，只讓正規化器更早辨識模型不接受的輸入。

## Implementation Contract

- **行為：** 百分比解碼後，任一 path segment 含 `str.isspace()` 字元時，正規化回傳無效；fetcher 記錄既有 invalid-path warning 並略過該項。
- **介面：** `normalize_popular_path(raw_path)` 的輸入與回傳型別不變；有效輸入仍回傳 canonical `/<segments>/` 字串，無效輸入回傳 `None`。
- **邊界：** `%09` 與 segment 尾端 `%20` 均須拒絕。原始輸入整體首尾空白仍由既有 `.strip()` 裁切。query 或 fragment 的空白不屬於 path segments，不能造成拒絕。
- **批次結果：** 無效項目被略過後，其他有效文章依 API 順序回傳，rank 從 1 連續遞增。
- **驗收：** 在 `tests/test_popular_fetcher.py` 驗證上述正規化邊界及混合有效/無效資料的 fetch 結果；執行 `tests/test_popular_fetcher.py` 和 `tests/test_popular_article_model.py`。
- **範圍：** 修改限於 `src/github_profile/fetchers/popular.py` 與 `tests/test_popular_fetcher.py`；不得更改模型或其他路徑規則。

## Risks / Trade-offs

- [Risk] 若檢查錯誤地套用到原始整段輸入或 query/fragment，可能拒絕原本可接受的路徑。 → [Mitigation] 僅檢查解析後、解碼後的 path segments，並以 query/fragment 含空白的案例驗證裁切順序。
- [Trade-off] `str.isspace()` 會拒絕所有 Unicode whitespace，不限 ASCII 空格與 tab；這與模型對 whitespace 的既有拒絕條件一致。

