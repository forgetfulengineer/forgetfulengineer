﻿## Problem

`docs/spectra/specs/fetch-latest-articles/spec.md` 的 `Requirement: Fetch Atom feed over HTTP` 僅描述相對 entry `<link>` 會以最終回應 URL 解析，且 `Scenario: Relative entry link resolved against final response URL` 未說明回應不含 `Content-Location` 標頭的前提，亦缺少回應帶有 `Content-Location` 標頭時的優先解析情境，導致規格文件與現行程式行為及既有測試之間存在語意與覆蓋落差。

## Root Cause

在 `fix-atom-feed-fetching` 變更時，`_build_feed_response_headers`（`src/github_profile/fetchers/atom.py`）已實作「若 HTTP 回應帶有非空白 `Content-Location` 標頭，先以 `urllib.parse.urljoin(final_url, content_location)` 解析為絕對 URI 作為 `feedparser` 解析基底；否則退回使用最終回應 URL」的邏輯，並記錄於決策文件；但主規格 `docs/spectra/specs/fetch-latest-articles/spec.md` 僅概括記載最終回應 URL 解析行為，未同步寫入 `Content-Location` 優先序與對應情境，且 `tests/test_atom_fetcher.py` 僅測試無 `Content-Location` 的情境。

## Proposed Solution

1. 在 `fetch-latest-articles` delta spec 中更新 `Requirement: Fetch Atom feed over HTTP`，明確規範基底 URI 解析優先順序：當 HTTP 回應包含非空白 `Content-Location` 標頭時，先對最終回應 URL 解析為絕對 URI 後作為 `response_headers["content-location"]`；當 `Content-Location` 缺失或僅含空白時，才使用最終回應 URL；XML 內的 `xml:base` 則依 RFC 3986 由 `feedparser` 優先處理。
2. 更新 `Scenario: Relative entry link resolved against final response URL`，補上回應不含 `Content-Location` 標頭（或為空白）之前提條件；並新增 `Scenario: Relative entry link resolved against Content-Location header`，涵蓋絕對與相對 `Content-Location` 標頭的解析行為。
3. 在 `tests/test_atom_fetcher.py` 補齊針對 `Content-Location` 優先序（相對與絕對 `Content-Location`、以及空白 `Content-Location` fallback 至最終回應 URL）的單元測試，確保規格情境與測試 1-to-1 對應。

## Non-Goals

- 不修改 `src/github_profile/fetchers/atom.py` 現有 `_build_feed_response_headers` 或 `feedparser` 呼叫邏輯（現行實作已符合 `fix-atom-feed-fetching` 決策）。
- 不重構 `Article` 模型、封面解析或其他非相對連結解析相關之規格需求。

## Success Criteria

- `spectra validate "align-content-location-base-spec"` 與 `spectra analyze "align-content-location-base-spec" --json` 通過且無 Critical / Warning。
- `uv run pytest tests/test_atom_fetcher.py` 全數通過，包含新增的 `Content-Location` 優先序測試案例。
- `uv run ruff check .` 與 `uv run ruff format --check .` 通過。

## Impact

- Affected specs: `fetch-latest-articles`
- Affected code:
  - Modified:
    - `tests/test_atom_fetcher.py`（補齊 `Content-Location` 基底解析優先序單元測試）
  - New: (none)
  - Removed: (none)

