## Problem

Algolia hit 明確提供空字串、0、False、None 或空物件作為 categories／tags 時，目前會被轉為空清單，讓無效 metadata 被接受。

## Root Cause

resolve_algolia_record() 使用 record.get(...) or []，將缺欄位與 falsey 值混為一談，繞過 Article 的 list[str] 驗證。

## Proposed Solution

僅在欄位不存在時預設空清單，將已提供的值原樣交給 Article 驗證。沿用既有例外處理拒絕無效 hit，並補上規格與測試。

## Non-Goals

不變更 Article 公開契約、其他 fetcher、批次錯誤處理、熱門排名或 README 更新流程。無資料遷移需求。

## Success Criteria

- pytest 驗證缺欄位預設為空清單，合法字串清單完整保留。
- pytest 驗證兩欄位各自收到空字串、0、False、None、空物件或含整數清單時回傳 None，其他有效 hit 不受影響。
- `uv run ruff check src tests` 通過。

## Impact

- Affected specs: fetch-popular-articles
- Affected code:
  - 修改 src/：src/github_profile/fetchers/algolia.py
  - 修改 tests/：tests/test_algolia_fetcher.py
  - 新增與刪除程式檔案：無
