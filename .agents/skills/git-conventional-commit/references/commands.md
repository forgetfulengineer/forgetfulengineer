# 指令與檔案 I/O（跨 shell）

本檔所有 git 指令在 bash、zsh、PowerShell、cmd 的寫法完全相同，**只有「寫檔」與「預檢」因 shell 而異**（§C、§D）。指令都在**儲存庫根目錄**執行（先確認工作目錄就是 `git rev-parse --show-toplevel` 的輸出）。暫存檔一律放在 `.git` 內，路徑用 `git rev-parse --git-path <檔名>` 取得（§G）。**模式 B（`.git` 不可寫）不寫任何檔案**，只用 §A、§F，其餘寫檔相關章節（§B–§E、§G）都屬於模式 A。

## §A 前置檢查與儲存庫慣例（所有 shell 相同）

| 目的 | 指令 | 判讀 |
|---|---|---|
| 是否在儲存庫內 | `git rev-parse --is-inside-work-tree` | 失敗（非 0）→ 非儲存庫 |
| 是否有暫存變更 | `git diff --staged --quiet` | 退出碼 **0 = 無暫存**，**1 = 有暫存** |
| 暫存了哪些檔案 | `git -c core.quotepath=false diff --staged --name-status` | 顯示用；中文檔名在 Windows 5.1 的輸出可能亂碼，需要精確名稱時改用 §B 的檔案輸出 |
| 暫存檔名清單（排除刪除） | `git -c core.quotepath=false diff --staged --name-only --diff-filter=d` | 敏感檔名檢查用 |
| merge 進行中 | `git rev-parse -q --verify MERGE_HEAD` | 退出碼 0 = 進行中 |
| cherry-pick 進行中 | `git rev-parse -q --verify CHERRY_PICK_HEAD` | 退出碼 0 = 進行中 |
| revert 進行中 | `git rev-parse -q --verify REVERT_HEAD` | 退出碼 0 = 進行中 |
| rebase 進行中 | `git status` | 輸出顯示 rebase 進行中（或標頭為 `rebase in progress`） |
| 最近的 commit 風格 | `git log -n 10 --oneline` | 只用來學習 scope 命名；中文主旨在 5.1 可能亂碼，不影響 scope 判讀 |

「退出碼」由你的執行工具回報；若工具不顯示退出碼，改以輸出判斷：`git diff --staged --name-only` 沒有任何輸出即為無暫存。

## §B 讀取變更內容（模式 A）

1. 看規模：`git diff --staged --stat`（以及 `git diff --staged --shortstat`）。
2. 取得 diff 檔案：

```
git -c core.quotepath=false diff --staged --output=<DIFF檔>
```

`<DIFF檔>` 取 `git rev-parse --git-path gcc-staged.diff` 的輸出（見 §G）。再用檔案工具讀取。`--output` 由 git 直接寫檔，不經 shell，所以不受 Windows 主控台編碼影響。

**diff 很大時**（新增與刪除合計數千行，或 `--stat` 列出 `package-lock.json`、`pnpm-lock.yaml`、`yarn.lock`、`*.min.js`、`*.map`）：不要讀整份。lockfile 與產生檔只憑 `--stat` 判斷為相依套件更新，其餘檔案逐檔取得：

```
git -c core.quotepath=false diff --staged --output=<DIFF檔> -- <檔案路徑>
```

路徑含空白時用雙引號包住（bash、PowerShell、cmd 皆可）。

## §C 寫入訊息檔（模式 A）

訊息檔路徑 `<MSG檔>` 取 `git rev-parse --git-path gcc-commit-msg.txt` 的輸出（見 §G）。內容就是完整的 Commit Message 原文。

### C1（首選）檔案寫入工具

用你的檔案建立 / 寫入工具，以 **UTF-8（無 BOM）** 寫入。這不經過 shell 的中文通道，是最安全的方式。

**寫完用檔案讀取工具讀回**，確認內容與你要寫的訊息一致；若讀到亂碼或 `?`，視為失敗，不可提交。部分 agent 的檔案工具在 Windows 上也曾回報過非英文字元被改寫，所以要驗證，不要假設。

### C2 bash / zsh / Git Bash / WSL（先做 §J）

delimiter 的單引號**不可省略**，它讓 `` ` ``、`$`、`\`、`"` 都原樣保留：

```bash
cat > "$(git rev-parse --git-path gcc-commit-msg.txt)" <<'EOF'
fix(auth): 修正 `useAuth` 在 $HOME 路徑下的錯誤

- 呼叫 `refresh()` 後 $TOKEN_TTL 未重設
EOF
```

訊息本身若有單獨一行 `EOF`，換用其他 delimiter。

### C3 PowerShell（5.1 與 7 通用；先做 §J）

用**單引號** here-string（`@'` 與 `'@`，結尾的 `'@` 必須在行首），並明確以 UTF-8 無 BOM 寫入：

```powershell
$f = [System.IO.Path]::Combine((Get-Location).Path, (git rev-parse --git-path gcc-commit-msg.txt))
$msg = @'
fix(auth): 修正 `useAuth` 在 $HOME 路徑下的錯誤

- 呼叫 `refresh()` 後 $TOKEN_TTL 未重設
'@
[System.IO.File]::WriteAllText($f, $msg, (New-Object System.Text.UTF8Encoding $false))
```

- 不要用 `Out-File`、`Set-Content`、`Add-Content`、`>`、`Tee-Object`：Windows PowerShell 5.1 預設寫成 UTF-16 或 ANSI。
- `[System.IO.Path]::Combine` 而不是 `Join-Path`：前者遇到絕對路徑（worktree 時 git 回報絕對路徑）會直接採用該路徑。
- 之後的 git 指令需要路徑時使用同一個 `$f`。

### C4 cmd.exe

`echo ... > 檔案` 受主控台字碼頁影響，且無法安全寫入多行中文與特殊字元，**不要使用**。改用 C1，或在 PowerShell 內執行 C3。

## §D 提交前預檢訊息檔（模式 A；C2、C3 必做，C1 建議也做）

預檢的目的是擋下三種編碼事故：UTF-16 檔案、帶 BOM 的檔案（git 會把 BOM 原樣存進訊息）、中文被轉成 `?`。

**預檢的限制**：它抓得到 `?`，但**抓不到亂碼**。UTF-8 位元組若被當成 cp950 或 cp1252 解讀後再寫出，結果仍是合法的非 ASCII 位元組，會通過預檢。所以透過 shell 寫中文時，一定要先做 §J；預檢只是第二道防線。CRLF 不需處理，git 預設的清理會移除行尾的 CR。

**通過條件（三項皆須成立）：**
1. `nul = 0`（有 NUL 位元組代表是 UTF-16）
2. 檔案開頭 3 個位元組**不是** `255 254`、`254 255`、`239 187 191`
3. `nonascii > 0`（訊息含中文，其位元組都大於 127；為 0 代表中文已遺失）

### bash / zsh

```bash
F="$(git rev-parse --git-path gcc-commit-msg.txt)"
echo "head=$(od -An -tu1 -N3 "$F")  nul=$(LC_ALL=C tr -cd '\000' < "$F" | wc -c)  nonascii=$(LC_ALL=C tr -cd '\200-\377' < "$F" | wc -c)"
```

### PowerShell

```powershell
$b = [System.IO.File]::ReadAllBytes($f)
"bytes=$($b.Length) nonascii=$(@($b | Where-Object { $_ -gt 127 }).Count) nul=$(@($b | Where-Object { $_ -eq 0 }).Count) head=$($b[0]),$($b[1]),$($b[2])"
```

預檢輸出全是 ASCII 數字，不會因為主控台編碼而失真。**未通過就不要提交**：改用 C1 重寫檔案，仍失敗則告知使用者。

## §E 提交（模式 A）

```
git commit -F <MSG檔>
```

退出碼 0 即成功，不需要再執行其他指令。

**失敗時不繞過**，依錯誤種類處理：

| 錯誤 | 處理 |
|---|---|
| **寫入類**：與寫入 `.git` 有關的權限錯誤。實測過的例子：`Unable to create '.../.git/index.lock': Permission denied`（整個 `.git` 唯讀）、`insufficient permission for adding an object to repository database .git/objects`（只有物件庫唯讀）、`cannot lock ref 'HEAD': Unable to create '.../refs/heads/<branch>.lock': Permission denied`（只有 refs 唯讀）；其他平台可能是 `Operation not permitted`、`Access is denied`、`Read-only file system`。文字不固定，以「錯誤指向 `.git` 內的路徑且原因是權限 / 唯讀」判斷 | 探測（§I）沒有涵蓋到這種部分保護。**改走模式 B**：不重試、不修改權限或 ACL、不要求提升權限，直接回傳訊息 |
| 未設定 `user.name` / `user.email` | 回報，請使用者設定；不要代為設定；附上訊息 |
| GPG 簽章失敗 | 回報，不要加 `--no-gpg-sign`；附上訊息 |
| commit-msg hook 拒絕訊息 | 依錯誤說明修正訊息後重試一次；仍失敗則回報並附上訊息 |

## §F 直接讀取 diff（模式 B；或模式 A 沒有檔案工具時）

模式 B 不能寫檔，只能讀 stdout：

```
git -c core.quotepath=false diff --staged --stat
git -c core.quotepath=false diff --staged
```

**輸出可能被截斷**：有些 agent（例如 Codex）會限制單次指令輸出的長度，超過時只保留頭尾、中間以 `truncated` / `omitted` 之類的標記取代。看到截斷標記，或 diff 超過約 200 行，就不要一次讀整份：

1. 用 `--stat` 找出異動的檔案。
2. 逐檔讀取：`git -c core.quotepath=false diff --staged -- <檔案路徑>`（路徑含空白時用雙引號包住）。
3. lockfile、`*.min.js`、`*.map` 只憑 `--stat` 判斷為相依套件更新或產生檔。

**中文顯示的編碼（讀取方向）**：native 程式（git）的輸出，由 PowerShell 以 `[Console]::OutputEncoding` 解碼。

- bash / zsh：終端通常是 UTF-8，直接讀。
- **PowerShell**：先執行下面這行，再執行 git 指令；輸出 `65001` 表示解碼為 UTF-8：

```powershell
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch {}; [Console]::OutputEncoding.CodePage
```

  - 有些 agent 已自動加上這行（Codex 的 PowerShell wrapper 會在每次指令前設定 UTF-8，且設定失敗時不報錯，例如受限的 ConstrainedLanguage 環境），此時輸出 `65001` 即可。
  - 若輸出不是 `65001`，或設定被環境擋下，中文內容可能是亂碼。**不要猜亂碼的意思**：改以英文識別字、檔名與程式結構判讀變更，並在 body 中只描述你確定的事實。
- cmd（UTF-8 字碼頁 65001）：通常不需處理。

## §G 暫存檔位置（模式 A）

`<DIFF檔>` 與 `<MSG檔>` 放在 `.git` 目錄內：

```
git rev-parse --git-path gcc-staged.diff
git rev-parse --git-path gcc-commit-msg.txt
```

這個路徑在所有 OS 一致，在 worktree 與 submodule 也正確，且不會出現在 `git status`、不會被 `git add` 誤納入，也不需要事後刪除。模式 A 的前提是 `.git` 可寫（§I 已探測）。

唯一建議清理的情況：偵測到敏感資訊時，順手刪除 `gcc-staged.diff`（檔案工具，或 bash：`rm -f "$(git rev-parse --git-path gcc-staged.diff)"`；PowerShell：`Remove-Item -LiteralPath ([System.IO.Path]::Combine((Get-Location).Path, (git rev-parse --git-path gcc-staged.diff))) -Force -ErrorAction SilentlyContinue`）。

## §H 禁止

| 不要這樣做 | 原因 |
|---|---|
| `git commit -m` 搭配含中文、反引號或 `$` 的訊息 | shell 展開、字碼頁改寫 |
| `echo "..." > 檔案`、`Out-File`、`Set-Content`、`Tee-Object` | PowerShell 5.1 寫成 UTF-16 / ANSI |
| `git diff ... > 檔案`（shell 轉向） | 同上；改用 `--output=` |
| `git commit --amend`、`--no-verify` | 改寫歷史、繞過檢查 |
| 修改 `.git` 的權限或 ACL、要求提升權限、改把暫存檔寫到專案根目錄或系統暫存目錄來繞過限制 | 那是環境的安全設定；`.git` 不可寫時走模式 B（見 §I） |

## §I 判定模式：探測 `.git` 是否可寫

目的：在任何寫入動作之前，確認能否在 `.git` 內建立並刪除檔案。這正是模式 A 需要的能力（暫存檔、`git commit` 的 `index.lock`）。探測檔名固定為 `gcc-probe.tmp`，建立後立即刪除，不會影響 git 的任何狀態；不要拿 `index.lock` 當探測檔，殘留會擋住之後的 git 指令。

**判讀：輸出 `GIT_DIR_WRITABLE` → 模式 A；輸出 `GIT_DIR_DENIED`，或指令本身無法執行 → 模式 B。**

### bash / zsh / Git Bash / WSL

```bash
P="$(git rev-parse --git-path gcc-probe.tmp)"
if { : > "$P" && rm -f "$P"; } 2>/dev/null; then echo GIT_DIR_WRITABLE; else echo GIT_DIR_DENIED; fi
```

### PowerShell（5.1 與 7 通用）

```powershell
$p = [System.IO.Path]::Combine((Get-Location).Path, (git rev-parse --git-path gcc-probe.tmp))
try { [System.IO.File]::WriteAllText($p, 'x'); Remove-Item -LiteralPath $p -Force -ErrorAction Stop; 'GIT_DIR_WRITABLE' } catch { 'GIT_DIR_DENIED' }
```

### cmd.exe / 檔案工具

cmd 的重新導向受路徑格式影響，探測請改在 PowerShell 內執行。檔案工具只有在能「建立並刪除」時才適合當探測；工具被環境擋下也算 `GIT_DIR_DENIED`。

### 為什麼這樣判斷

- 已知會限制 `.git` 的環境：Codex 預設的 `workspace-write` 沙箱把 `<工作區>/.git` 遞迴保護為唯讀（`.git` 是指向別處的檔案時，其指向的目錄也會被保護）；在 macOS / Linux 的錯誤通常是 `Operation not permitted`，Windows 則是 Deny Write ACL。這些環境中，`git commit` 因無法建立 `.git/index.lock` 而失敗。
- 探測只驗證「能否在 `.git` 根目錄建立檔案」。若只有 `.git/objects` 或 `.git/refs` 被保護，探測會通過但提交會失敗（實測兩種都會），§E 會把這種寫入類錯誤轉為模式 B。
- 探測失敗的代價很低（回傳訊息、由使用者自行提交），誤判為可寫的代價較高（流程做到一半才失敗），所以無法確定時一律當作模式 B。

## §J 中文金絲雀自檢（透過 shell 寫入中文之前必做）

**目的**：驗證「你輸入在指令裡的中文，到達 shell 行程時是否仍是正確的 Unicode」。已知風險：Windows PowerShell 5.1，以及非 UTF-8 的系統字碼頁（例如繁體中文 Windows 的 950）下，經過指令通道的中文可能被改寫成 `?` 或亂碼。§D 預檢只抓得到 `?`，抓不到亂碼，所以要用已知答案的字串直接驗證。

**何時做**：只在要用 shell 寫中文（C2、C3）時做，每個 session 做一次。用檔案工具寫入（C1）不需要，改用讀回驗證。

金絲雀字串固定為 `繁體中文`（碼點 U+7E41 U+9AD4 U+4E2D U+6587）。**必須把這四個字直接打在指令裡**（這才是在測試通道），不要用跳脫碼組出來。

### PowerShell

```powershell
('繁體中文'.ToCharArray() | ForEach-Object { '{0:X4}' -f [int]$_ }) -join ' '
```

正確輸出：`7E41 9AD4 4E2D 6587`

### bash / zsh / Git Bash / WSL

```bash
printf '%s' '繁體中文' | od -An -tx1
```

正確輸出：`e7 b9 81 e9 ab 94 e4 b8 ad e6 96 87`

### 判讀

| 輸出 | 意義 | 處理 |
|---|---|---|
| 與正確輸出**完全一致** | 通道可信 | 可以用 C2 / C3 寫中文 |
| `003F 003F 003F 003F`（或 `3f 3f 3f 3f`） | 中文被改成 `?` | 不可用 shell 寫中文 |
| 含 `FFFD`（或 `ef bf bd`）、或其他不同的碼點 | 中文被亂碼化 | 不可用 shell 寫中文 |

**自檢未通過，且沒有可用的檔案工具時**：模式 A 無法安全完成，改走模式 B（回傳訊息）。回傳的訊息是你自己輸出的文字，不經過 shell，所以不受影響。

### 實測依據

下列損壞情況都已用此金絲雀實測：UTF-8 位元組被當成 cp950、cp1252、cp437 解讀後再寫出（輸出都含 `FFFD` 或不同碼點），以及中文被替換成 `?`。這些損壞後的文字，除了 `?` 之外，都能通過 §D 預檢。
