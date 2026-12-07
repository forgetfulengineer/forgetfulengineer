## Problem

1. 當 Atom Feed 中的文章 `<published>` 時間字串帶有小數秒（例如同秒內發布的多篇文章或同 URL 的重複項目），`_parse_published` 會遺失微秒精度，導致同秒內文章的排序與去重退化為依 Feed 出現順序決定。
2. 當 `<category>` 元素的 `scheme` 屬性包含畸形 URI（例如在 Python 3.14 中會觸發 `urllib.parse.urlparse` 拋出 `ValueError` 的無效 IPv6 括號語法）時，`_extract_categories_and_tags` 會直接讓 `ValueError` 向外逸出，導致單一異常分類標籤中斷整份 Feed 的解析。

## Root Cause

1. `src/github_profile/fetchers/atom.py` 的 `_parse_published` 優先讀取 `feedparser` 產生的 `entry.get("published_parsed")`（`time.struct_time` 僅保留整數秒 `tm_sec`），使後方 `datetime.fromisoformat` 的解析分支在多數情境下無法觸發，直接捨棄了原始 `published` 字串中的小數秒資訊。
2. `src/github_profile/fetchers/atom.py` 的 `_extract_categories_and_tags` 直接對 `scheme` 呼叫 `urlparse(scheme).path` 而未攔截 `ValueError`。

## Proposed Solution

1. 調整 `_parse_published` 的解析順序：優先以 `datetime.fromisoformat` 解析原始 `published` 字串（保留微秒精度並正規化為 UTC naive `datetime`）；僅當 `published` 缺失、非字串、空白或 `fromisoformat` 拋出 `ValueError`（如 RFC 2822 等非 ISO-8601 格式）時，才 fallback 至 `entry.get("published_parsed")`。此做法直接保留原始精度並維持既有非 ISO 格式相容性（延續 `fetch-latest-articles` 決策「2. 精簡 `Article` 模型與 UTC `date` 日期正規化」）。
2. 在 `_extract_categories_and_tags` 中以 `try ... except ValueError` 包裹 `urlparse(scheme)`：遇到無效 URI 時記錄警告並略過該 `<category>` 元素，確保單筆異常分類不影響同一篇文章或整份 Feed 的解析（延續 `fetch-latest-articles` 決策「3. 依 `category.scheme` 路徑分類並忽略未預期值」）。

## Success Criteria

- `uv run pytest tests/test_atom_fetcher.py` 通過：包含同秒不同微秒文章依新到舊正確排序、同秒不同微秒同 URL 去重保留較新者、非 ISO-8601 日期仍可透過 `published_parsed` 成功解析，以及包含畸形 `scheme` 的 `<category>` 被安全略過而不中斷 Feed 解析。
- `uv run ruff check src tests` 與 `uv run ruff format --check src tests` 無錯誤。

## Impact

- Affected specs: fetch-latest-articles
- Affected code:
  - Modified:
    - `src/`：`src/github_profile/fetchers/atom.py`
    - `tests/`：`tests/test_atom_fetcher.py`
  - New: none
  - Removed: none
