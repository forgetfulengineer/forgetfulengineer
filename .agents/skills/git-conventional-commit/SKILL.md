---
name: "git-conventional-commit"
description: 分析 Git 暫存區（Staged area）的變更，依據 Conventional Commits 規範自動產生並提交繁體中文 Commit Message。**只有在使用者明確呼叫 `git-conventional-commit` 這個 skill 名稱時才觸發**，例如「使用 git-conventional-commit」、「執行 git-conventional-commit skill」、「呼叫 git-conventional-commit」。不得因「commit」、「提交」、「git add」、「暫存」等關鍵字自動觸發。
---

# Git Conventional Commit 智能分析

分析 Git 暫存區變更，依 Conventional Commits 規範產生**繁體中文** Commit Message，並依環境能力決定「直接提交」或「只回傳訊息」。

核心原則：只提交使用者已暫存的內容，不替使用者改動暫存區、不繞過任何檢查。commit 寫入歷史後難以乾淨撤回，所以每個階段寧可停下回報，也不要猜測或自行補救。

## 兩種執行模式

`git commit` 一定要寫入 `.git`（`index.lock`、物件庫、refs）。有些 agent 環境會把 `.git` 設為唯讀，例如 Codex 的 `sandbox_mode = "workspace-write"` 會把工作區內的 `.git` 遞迴保護為唯讀。因此流程第 2 步會先探測，決定模式：

| 模式 | 條件 | 結果 |
|---|---|---|
| **A 提交模式** | `.git` 可寫入 | 完成 `git commit` |
| **B 提議模式** | `.git` 不可寫入 | **不提交、不寫任何檔案**，回傳預計提交的 Commit Message |

兩種模式的敏感資訊檢查、訊息撰寫規則完全相同，訊息都必須依暫存內容撰寫並符合 Conventional Commits；差別只在「如何讀 diff」與「最後一步」。

## 跨平台設計（先讀這段）

本 skill 不含任何 script，只依賴 git，因此在 Windows（PowerShell 5.1 / 7、cmd）、macOS、Linux 都適用。Windows 上常見的亂碼與引號錯誤，來自 shell 對中文與特殊字元的處理，因此全程遵守：

1. **（模式 A）中文訊息一律寫成 UTF-8 檔案，再用 `git commit -F <檔案>` 提交。** 不用 `git commit -m` 傳訊息：雙引號內的反引號與 `$` 會被 shell 展開（`` `useAuth` `` 會被當成指令執行而消失），中文也可能被主控台字碼頁改寫成 `?`。
2. **（模式 A）讀取 diff 用 `--output=<檔案>` 讓 git 自己寫檔，再用檔案工具讀取**，不把中文內容經過 shell 管線。模式 B 無法寫檔，改讀 stdout（編碼注意事項見 `commands.md` §F）。
3. **不使用管線、`>` 轉向、`Out-File`、`Set-Content`、`echo ... > 檔案` 寫訊息或讀 diff**，這些在 Windows PowerShell 5.1 會產生 UTF-16 或 ANSI。
4. **不信任 shell 的中文通道。** 在非 UTF-8 的系統字碼頁（例如繁體中文 Windows 的 950）或 Windows PowerShell 5.1，你輸入在指令裡的中文可能被改成 `?` 或亂碼，而且亂碼仍是合法的非 ASCII 位元組，編碼預檢抓不到。需要透過 shell 寫入中文時，一律先做 `commands.md` §J 的金絲雀自檢。

具體指令與各 shell 的備援寫法在 `references/commands.md`，**執行任何 git 指令前先讀它**。

## 流程

### 1. 前置檢查

依 `commands.md` §A 執行：

- 不在 Git 儲存庫內 → 告知使用者並終止。
- 沒有暫存變更 → 告知並**終止**，不執行任何 commit：
  > ⚠️ 目前無暫存檔案（No staged changes found），請先執行 `git add <file>` 後再試。
- merge / rebase / cherry-pick / revert 進行中 → 先詢問使用者，因為這類 commit 通常已有預設訊息。

### 2. 判定模式

依 `commands.md` §I 探測 `.git` 能否建立並刪除檔案：輸出 `GIT_DIR_WRITABLE` → 模式 A；`GIT_DIR_DENIED`（或探測本身失敗）→ 模式 B。**保守原則**：無法確定時當作模式 B，因為它不會改動任何東西。

不要為了通過探測而要求提升權限、改用沙箱外執行，或修改權限 / ACL。

### 3. 讀取變更與敏感資訊檢查

- 依 `references/secret-rules.md`：**先檢查暫存的檔名**（命中就不必讀內容），再讀 diff 檢查新增行。
- 讀取方式依模式：A 依 `commands.md` §B（`--output` 寫入 `.git` 內的檔案再讀取）；B 依 §F（直接讀 stdout，不寫檔）。
- **確認讀到完整內容**：輸出若含 `truncated`、`omitted` 之類的截斷標記（有些 agent，例如 Codex，會截斷過長的指令輸出，只保留頭尾），代表你沒看到完整的 diff。改用 `--stat` 找出檔案，再逐檔讀取（§F）。沒讀完整，就不能根據殘缺的內容判斷「變更很小，不需要 body」。
- 中文內容顯示為亂碼（`?`、`�`、奇怪的拉丁字母）→ 依 `commands.md` §F 與 §J 處理。

偵測到敏感資訊時終止，只列檔名與大約行號，**不重印疑似金鑰的內容**：
> 🚨 **安全警告**：偵測到可能包含敏感資訊的檔案或內容（`<檔名>[:<行號>]`）。為保護資料安全，已終止提交。請先 `git restore --staged <file>` 移出暫存區並確認內容；若該金鑰曾被提交或推送，請視為已外洩並重新產生。

使用者在後續訊息中**明確確認為誤判**（例如測試用假金鑰）時，才可繼續。兩種模式都會做這項檢查，模式 B 也不例外。

### 4. 了解儲存庫慣例

最近 10 筆 commit 主旨（`commands.md` §A），沿用歷史中已出現的 scope 名稱。

### 5. 撰寫 Commit Message

**撰寫前先讀 `references/message-spec.md`**（type 清單、scope、footer、檢查清單），並參考 `references/examples.md` 的正反例。同時有多種性質的變更時，**不要自行拆分**（拆分要改動暫存區），先詢問使用者。

以下是最常被漏掉的要點，直接照做：

1. **格式**：`type(scope)!: 主旨`，type 必填；主旨用繁體中文、動詞開頭、不以句號結尾、顯示寬度 ≤ 50（中文字寬 2）。
2. **body 判定：每次都要做，不可省略。** 符合下列**任一項**就必須寫 body（標題後空一行，用 `- ` 條列具體變更與原因）：
   - 變更涉及 2 個以上檔案，且各檔案有不同作用（例如實作、設定、型別、文件各一份）
   - 新增或改變了**行為、數值、門檻、上限、預設值、錯誤處理或相容性**——body 要寫出具體數值與原因（例如「限制回應本文最大為 1 MiB，避免記憶體暴增」；只寫「限制大小」不夠）
   - 修正 bug，且根因無法從主旨看出來（寫根因與修正方式）
   - 非測試、非產生檔的程式碼異動約 30 行以上

   **可以只有主旨**的情況：純文件 / 註解 / 格式 / 拼字、版本或相依套件升級、revert、單一檔案內不改變行為的小改動。**不確定時寫 body。**
3. **破壞性變更**：標題 `!` 與 footer `BREAKING CHANGE:` 必須並用。
4. 輸出前逐項對照 message-spec 的「提交前自我檢查清單」。

### 6. 輸出結果

**模式 A：提交**（`commands.md` §C–§E）

1. 把訊息寫成 UTF-8 檔案。**首選檔案工具**，寫完用檔案工具讀回，確認中文內容與預期一致（出現亂碼視為失敗）。**只能用 shell 寫檔時，先做 `commands.md` §J 的中文金絲雀自檢**；沒有完全通過，就不可以用 shell 寫中文，改走模式 B。
2. **提交前預檢訊息檔**（§D：編碼、BOM、是否含中文）。預檢不通過就不能提交。
3. `git commit -F <檔案>`；退出碼 0 即成功。
4. 失敗時：
   - **寫入類錯誤**：任何與「寫入 `.git`」有關的權限錯誤，例如 `Unable to create '.../.git/index.lock'`、`cannot lock ref 'HEAD': Unable to create '...lock'`、`insufficient permission for adding an object to repository database`，尾端常見 `Permission denied`、`Operation not permitted`、`Access is denied`、`Read-only file system`。各平台與各種部分唯讀的情況文字不同，不要依賴固定字串，以「錯誤指向 `.git` 內的路徑且原因是權限 / 唯讀」判斷 → 探測當時沒有涵蓋到（例如只有物件庫或 refs 被保護），**改走模式 B**：不重試、不繞過，回傳訊息。
   - **其他失敗**（未設定 `user.name` / `user.email`、GPG 簽章、hook 拒絕）→ 如實回報 git 的錯誤，不繞過檢查，並附上訊息；commit-msg hook 拒絕時，依錯誤說明修正訊息後重試一次。

**模式 B：提議**

不寫檔案、不執行 `git commit`，直接回傳你撰寫的訊息。訊息是你自己輸出的文字，不經過 shell，所以不會有 Windows 編碼問題。

### 7. 回報

格式固定：**第一行是狀態提示，空一行，接著用程式碼區塊放完整的 commit message（含 body 與 footer）**，除此之外不附 hash、檔案統計、提醒或其他說明。

| 結果 | 第一行（原文照寫） |
|---|---|
| 模式 A，commit 已完成 | `✅ commit 已完成` |
| 模式 B（探測為不可寫，或提交時遇到寫入類錯誤） | `⚠️ commit 受限（此環境無法寫入 .git），需自行 commit` |

範例（模式 B）：

````
⚠️ commit 受限（此環境無法寫入 .git），需自行 commit

```
fix(popular): 限制熱門 API 回應本文大小

- 回應本文超過 1 MiB 時直接拋出錯誤，避免一次載入過大內容造成記憶體暴增
- 新增 MAX_BODY_BYTES 常數，方便日後調整上限
```
````

訊息用你自己撰寫的原文，不要用 shell 輸出轉述（Windows 5.1 的輸出可能是亂碼）。終止或失敗時（無暫存、敏感資訊、需要詢問使用者、非寫入類的 git 錯誤）才依前述各步驟說明原因。

## 絕對不做

- 無暫存變更時不執行 `git commit`；模式 B 永遠不執行 `git commit`。
- 偵測到敏感資訊時不繼續提交，也不重印該內容；未經使用者明確確認，不當作誤判放行。
- 不用 `git commit -m` 傳遞中文訊息；不用 `>`、`Out-File`、`Set-Content` 寫訊息檔；金絲雀自檢未通過時，不用 shell 寫入中文。
- 不使用 `--no-verify`、`--amend`，也不執行 `git add`、`git push`、`git reset`——使用者只要求提交已暫存的內容。
- 不修改 `.git` 或任何檔案的權限 / ACL；不要求提升權限或沙箱外執行；`.git` 不可寫就走模式 B，不用其他方式繞過。
- 模式 B 不寫入任何檔案（`.git`、專案目錄、系統暫存目錄皆然）。
- 不省略 type，不使用簡體中文。
