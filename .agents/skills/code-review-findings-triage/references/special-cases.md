# 特殊審查情境

## 1. Security Findings
工具標示 Security、Critical、High、Medium 不代表漏洞成立。須確認：
- 攻擊者是否能觸發該情境；所需權限與前提
- **信任邊界**：被指稱「不受信任」的輸入，在本專案實際來自哪裡（常數 / 設定 / 參數 / 外部 API）
- 是否存在實際攻擊路徑，以及是否有權限隔離、輸入驗證或其他防護
- 是否可能造成敏感資訊洩漏、權限提升、未授權存取、拒絕服務或供應鏈攻擊

常見的條件式 Finding（Sourcery 的「When an untrusted caller controls…」型）判斷方式：
1. 拆出每個前提，逐一在程式碼中找對應。
2. 若前提只在「呼叫端為惡意或被入侵」時成立，而該呼叫端是同 Repository 內受信任的程式碼，通常屬 hardening，而非可利用漏洞。
3. 但若該函式是對外公開介面（被套件匯出、可由他人程式呼叫），或參數可由外部資料流影響，前提較為現實，需提高評估。
4. hardening 仍可歸為 Recommended；說明「不修的風險」與「修的成本及副作用」（如新增限制可能破壞既有合法用途）。

常見類型的檢查要點：
- SSRF / 開放式重導向：URL 來源、`follow_redirects` 設定、目的地驗證
- 回應大小 / 資源耗盡：是否已有 timeout、串流讀取或大小限制；威脅來源是否現實
- 錯誤訊息洩漏：訊息是否含憑證、是否會被記錄到外部
- 日誌注入：遠端字串是否進入日誌、日誌格式是否為結構化（結構化日誌通常已轉義）

## 2. 第三方工具 Findings（Linter / Security Scanner）
- 確認原始工具名稱與 Rule ID（如 markdownlint MD058）
- 了解該規則實際檢查的內容；確認適用於目前語言、套件與版本
- 檢查是否為 False Positive；區分「原始工具的判斷」與「AI Review 工具對該結果的解讀」
- 確認專案 CI 是否本來就啟用該工具及設定（`.markdownlint*`、`pyproject.toml` 等）；若專案未啟用，修正價值較低
- 不因第三方工具提出 Finding 就認定成立

## 3. GitHub Actions / CI/CD（`.github/workflows/`）
- 檢查 Action 的版本與來源；區分 Tag、Commit SHA 的差異與版本更新風險
- 檢查 `permissions` 與 Token 權限範圍
- 分析 Secrets、Environment、Artifact 與 Job 之間的資料流
- 檢查第三方 Action 的執行權限與信任邊界
- 評估是否可能造成供應鏈攻擊、憑證洩漏或未授權 Repository 操作
- 優先參考 GitHub 官方 Actions Security Hardening 指引，並確認建議方案不會破壞既有 CI/CD 流程

## 4. 規格 / 文件類 Findings（spec、design、proposal、README、詞彙表）
- 先判斷 source of truth：規格、實作、測試，哪一個代表「期望行為」？依專案文件慣例與 Git 歷史判斷，不預設。
- 把規格條文、規格範例、實作、測試四者逐項對照；矛盾可能出在條文與範例之間（規格自相矛盾），而不只是實作偏離。
- 工具要求「同步更新正式規格、封存文件、設計文件、測試」時，分別判斷：
  - 正式（current）規格：通常需要保持與行為一致
  - 封存（archive）的變更文件：通常是歷史快照，是否應修改要看專案的封存慣例，需查專案文件或既有案例確認，不能預設
  - 測試：行為決策後才有修改依據
- 規格問題若涉及「需先做產品 / 設計決策」（例如某輸入應接受還是拒絕），應歸為 Needs Investigation 或在建議中明列待決策點，而非直接給單一答案。
