# 輸出格式（Review Report）

## A. 單項 Finding（完整格式）

### 1. Finding 概述
- **ID / Review Source：** CR-1 / CodeRabbit（或 Sourcery AI、Unknown）
- **問題類型 / 原始 Review Type：**
- **原始 Severity：** 未提供則填「未提供」
- **第三方工具及 Rule ID：** 若有
- **涉及位置（含 Commit）：**
- **原始問題描述（摘要）：**
- **原始修正建議（摘要）：**

### 2. 審查結論
- **問題是否存在：** 是 / 否 / 尚未確認
- **是否需要修正：** Required / Recommended / Not Required / Needs Investigation
- **實際風險：**
- **判斷依據：** 程式碼路徑與行號、執行條件、文件連結

### 3. 技術分析
Root Cause、發生條件（含前提逐項核對）、相關程式碼與資料流、工具判斷是否正確、影響範圍、是否有更合理的處理方式。

### 4. 建議處理方式
需修正：修改位置、方向、理由與預期效果、可能影響的模組、驗證方式。
不需修正：說明維持現狀的技術理由。

### 5. 驗證建議
僅列建議項目（Unit / Integration Tests、Type Check、Lint、Build、Security Checks、邊界條件），不宣稱已執行或已通過。

## B. 多項 Findings（3 項以上，建議結構）

順序：整體摘要 → 逐項分析 → 關聯與優先順序。

### 1. 整體摘要

| ID | Source | 位置 | 原始 Severity | 問題成立 | 修正必要性 | 一句話結論 |
|---|---|---|---|---|---|---|

統計：Findings 總數；成立 / 不成立 / 未確認；Required / Recommended / Not Required / Needs Investigation 各幾項。

### 2. 逐項分析
- Required / Recommended：使用 A 的格式，但可合併第 1 與 2 段以縮短。
- Not Required：只寫「結論、判斷依據、維持現狀的理由」。
- Needs Investigation：寫「已確認什麼、缺什麼、如何取得」。
- 不重複貼上原始評論全文，用一句話摘要並附位置。

### 3. 關聯、衝突與優先順序
- **關聯表**：哪些 Finding 同一 Root Cause、哪些只是位置相近但 Root Cause 不同。
- **衝突**：互相矛盾，或與規格 / 測試矛盾的建議，以及取捨。
- **優先順序**：建議處理順序與理由；哪些可由同一項改善解決；需要先做的決策。
