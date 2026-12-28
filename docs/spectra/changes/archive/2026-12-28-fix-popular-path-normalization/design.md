## Context

熱門文章路徑由 Popular API、Atom URL 與 Algolia permalink 取得。既有 `normalize_popular_path()` 已是共用正規化器，但未重新編碼字面百分比；協調器以原始 `item.path` 查找正規化索引，可能誤觸 Algolia。

## Goals / Non-Goals

**Goals**

- 讓有效路徑重複正規化後維持相同值。
- 讓 Atom、Algolia 與協調器使用同一套路徑比對規則，保留輸出原始 path、rank 與順序。

**Non-Goals**

- 不修改 Article、PopularArticle 或 PopularArticleResult 的公開契約。
- 不變更排名、Atom 重複項目選取、Algolia slug 精確比對與批次錯誤處理。
- 不修改封存的 Spectra 文件或資料儲存流程。

## Decisions

### 保留字面百分比的編碼

在解碼與驗證路徑後，先將每段的字面百分比編碼為 `%25`，再編碼 `?`、`#`。因此 `/Topic/100%2520done/` 維持原值，`/Topic/100%20done/` 仍因解碼出空白而無效。反覆解碼直到沒有百分比會改變原始路徑語意，故不採用。

### 分離比對鍵與輸出資料

協調器為每筆輸入計算 canonical key，以該鍵查找 Atom、判定缺漏、索引與查找 Algolia 結果。建立結果時保留原始 PopularArticle；不同輸入若產生相同鍵，仍各自輸出。無效鍵不送外部查詢，輸出 fallback。直接使用原始路徑會使已命中的 Atom 文章誤判為缺漏。

### 保留既有來源優先規則

Atom 公開入口繼續接受原始路徑並共用正規化器。Algolia 維持既有 slug 與正規化 permalink 的唯一精確匹配規則，僅查詢有效的 Atom 缺漏項目。

## Implementation Contract

`normalize_popular_path()` 對有效結果滿足 `normalize(normalize(path)) == normalize(path)`。維持大小寫、Unicode、階層、分號及既有無效輸入拒絕規則。`fetch_popular_article_results()` 依輸入順序產生結果；Atom 命中時不送該筆 Algolia 查詢，缺漏時依原有錯誤契約處理。以四組 fetcher 測試與 Ruff 檢查驗證。範圍限於路徑正規化、比對鍵與相關測試及規格。

## Risks / Trade-offs

- 多層編碼的正規化輸出可能由 `%20` 改為 `%2520`。以回歸測試確認冪等性並更新規格範例。
- 多筆輸入可共用比對鍵。保留逐筆輸出，避免以字典取代輸入清單造成排名遺失。

