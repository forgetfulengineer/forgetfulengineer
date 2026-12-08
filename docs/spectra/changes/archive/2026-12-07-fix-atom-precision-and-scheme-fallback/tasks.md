## 1. 修正 Atom 時間精度與分類 scheme 容錯

- [x] 1.1 修改 `src/github_profile/fetchers/atom.py`（修改）中的 `_parse_published`，實作「1. 優先解析原始 ISO-8601 published 字串並保留 published_parsed 作為 Fallback」以滿足「Sort, deduplicate, and limit latest articles」需求：優先以 `datetime.fromisoformat` 解析 `entry.get("published")` 並正規化為 UTC naive `datetime`（保留微秒精度），僅在缺失、空白或 `ValueError` 時 fallback 至 `published_parsed`；驗證方式：執行 `uv run pytest tests/test_atom_fetcher.py -k "sub_second or fallback"`（實作於 2.1）與 `uv run ruff check src/github_profile/fetchers/atom.py`。
- [x] 1.2 [after: 1.1] 修改 `src/github_profile/fetchers/atom.py`（修改）中的 `_extract_categories_and_tags`，實作「2. 以 ValueError 捕捉畸形 category scheme 並記錄警告後略過」以滿足「Classify categories and tags by Atom category scheme」需求：以 `try ... except ValueError` 包裹 `urlparse(scheme)`，遇到畸形 URI 時記錄 `logger.warning` 並略過該 `<category>`，確保同文章其他有效分類與整份 Feed 解析不中斷；驗證方式：執行 `uv run pytest tests/test_atom_fetcher.py -k "malformed_scheme"`（實作於 2.2）與 `uv run ruff check src/github_profile/fetchers/atom.py`。

## 2. 補充單元測試與全量驗證

- [x] 2.1 [after: 1.1] 修改 `tests/test_atom_fetcher.py`（修改），新增涵蓋「Sort, deduplicate, and limit latest articles」的測試案例：同秒不同小數秒文章依微秒由新到舊排序、同秒不同小數秒同 URL 去重保留較新者，以及非 ISO-8601（RFC 2822）`published` fallback 至 `published_parsed`；驗證方式：執行 `uv run pytest tests/test_atom_fetcher.py` 全部通過。
- [x] 2.2 [after: 1.2, 2.1] 修改 `tests/test_atom_fetcher.py`（修改），新增涵蓋「Classify categories and tags by Atom category scheme」的測試案例：`<category>` 包含會觸發 `urlparse` `ValueError` 的畸形 `scheme`（如 `http://[::1`）時被安全略過並記錄警告，且同一 entry 的有效分類與整份 Feed 正常回傳；驗證方式：執行 `uv run pytest` 與 `uv run ruff check src tests`、`uv run ruff format --check src tests` 全數通過。
