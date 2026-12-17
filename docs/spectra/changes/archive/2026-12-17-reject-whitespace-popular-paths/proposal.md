## Problem

Popular API 回傳的文章路徑若在百分比解碼後有 segment 含空白，可能通過路徑正規化，接著在建立 `PopularArticle` 時觸發模型驗證錯誤，使整次熱門文章擷取失敗。單筆無效路徑應被略過，其他有效文章仍應回傳。

## Root Cause

`normalize_popular_path()` 目前拒絕空路徑及 `.`、`..` segments，但沒有拒絕解碼後含空白的 segment。模型驗證則會拒絕含空白的 canonical path，造成正規化器與模型契約不一致。

## Proposed Solution

在解碼並拆分 path segments 後，若任一 segment 含 `str.isspace()` 字元，就將路徑判定為無效，沿用既有 warning 與略過流程。保留輸入整體首尾空白的 `.strip()` 行為；查詢字串或 fragment 中的空白不屬於 path segment，不得因此拒絕路徑。

## Non-Goals

不改變 `PopularArticle` 模型行為、其他路徑驗證規則、API 欄位處理、去重方式或排名規則。

## Success Criteria

- `tests/test_popular_fetcher.py` 驗證解碼後含 tab 的 segment（例如 `%09`）與尾端空白（例如 segment 尾端 `%20`）會被拒絕。
- 同檔驗證整體輸入首尾空白仍會裁切，且 query 或 fragment 中的空白不會被當成 path segment 空白。
- fetcher 測試驗證含空白路徑會被略過，其他有效文章仍回傳且 rank 連續。
- `tests/test_popular_fetcher.py` 與 `tests/test_popular_article_model.py` 通過。

## Impact

- Affected specs: `fetch-popular-articles`
- Affected code:
  - Modified: `src/github_profile/fetchers/popular.py`
  - Modified: `tests/test_popular_fetcher.py`
  - `tests/test_popular_article_model.py` 僅作為回歸驗證，不預期修改

