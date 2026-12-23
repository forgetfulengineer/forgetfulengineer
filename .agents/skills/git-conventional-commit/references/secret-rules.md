# 敏感資訊檢查規則

目的：避免把金鑰、密碼、私鑰提交進歷史。這是**建議性防護**，靠你逐條比對；規則寫得具體、附正反例，是為了讓判斷穩定，並降低在認證相關變更中的誤報。

## 1. 先檢查檔名（命中就不必讀內容）

取得暫存檔名清單（`commands.md` §A，排除刪除的檔案），以**檔名（不含目錄）**比對。命中任一項 → 終止。

**視為敏感：**
- `.env`、`.env.*`（如 `.env.local`、`.env.production`）
- `*.pem`、`*.key`、`*.p12`、`*.pfx`、`*.keystore`
- `id_rsa`、`id_rsa.*`、`id_dsa`、`id_ecdsa`、`id_ed25519`、`id_ed25519.*`
- `credentials*.json`

**不視為敏感（範本與公開檔）：** `.env.example`、`.env.sample`、`.env.template`、`.env.dist`、`*.pub`（公鑰）。

## 2. 再檢查內容（只看新增行）

只看 diff 中以 `+` 開頭的新增行（不含 `+++` 檔頭）。**刪除含金鑰的行是好事，不要阻擋**。`package-lock.json`、`pnpm-lock.yaml`、`yarn.lock`、`*.min.js`、`*.map` 不掃（內容是雜湊與產生碼）。

新增行出現任一種 → 終止：

| 類型 | 特徵 |
|---|---|
| 私鑰 | `-----BEGIN` + `PRIVATE KEY` + `-----`（含 `RSA`、`EC`、`OPENSSH` 等變體） |
| AWS 金鑰 | `AKIA` 加 16 個大寫英數字 |
| GitHub 權杖 | `ghp_`、`gho_`、`ghu_`、`ghs_`、`ghr_` 開頭，後接 36 個以上英數字 |
| Slack 權杖 | `xoxb-`、`xoxa-`、`xoxp-`、`xoxr-`、`xoxs-` 開頭，後接 10 個以上字元 |
| 通用 API 金鑰 | 獨立出現的 `sk-` 後接 20 個以上英數字、`_`、`-`（前一字元不是英數字，避免誤中 `task-...`） |
| **寫死的憑證** | 變數 / 欄位名稱含 `password`、`passwd`、`secret`、`api_key`（含 `apiKey`）、`token`、`private_key`、`access_key`，並被指定為**引號內、至少 8 個字元的字串字面值** |

「寫死的憑證」必須同時符合：(a) 名稱含上述字樣；(b) 值是**引號包住的字面值**；(c) 值至少 8 個字元；(d) 值不含 `$`、`{`、`<`、`>`、空白（這些通常是模板或佔位）；(e) 不是明顯的佔位字（含 `your`、`example`、`sample`、`placeholder`、`changeme`、`dummy`、`fake`、`redacted`、`xxxx`、`****`）。

## 3. 正反例

**不應阻擋（一般程式碼，認證相關變更中很常見）：**

| 新增行 | 原因 |
|---|---|
| `export interface OAuthProvider { token: string; secret?: string }` | 型別宣告，沒有字串字面值 |
| `const token = await provider.getToken();` | 值是函式呼叫 |
| `password: z.string().min(8)` | 驗證 schema |
| `const apiKey = process.env.API_KEY;` | 從環境變數讀取 |
| ``headers: { Authorization: `Bearer ${accessToken}` }`` | 模板字串，含 `${` |
| `apiKey = "your-api-key-here"` | 佔位字 |
| `API_KEY=`（在 `.env.example`） | 範本檔，值為空 |
| 刪除一行含 `AKIA...` 的程式碼 | 只掃新增行 |

**應阻擋：**

| 新增行 | 原因 |
|---|---|
| `const apiKey = "a8f3k2m9x7q1w5z0";` | 寫死的字面值，無佔位字 |
| `aws_access_key_id = "AKIAABCDEFGHIJKLMNOP"` | AWS 金鑰格式 |
| `GITHUB_TOKEN: "ghp_` 後接 36 個英數字 | GitHub 權杖格式 |
| 新增檔 `config/server.pem` | 敏感檔名 |

## 4. 邊界判斷

- **不確定時視為命中**，交給使用者確認；但先套用上面的排除條件，避免對一般程式碼誤報。
- 測試用的假金鑰（如測試檔裡的 `AKIAABCDEFGHIJKLMNOP`）仍會命中；使用者確認為誤判後即可繼續。
- 值是很長的隨機字串、但變數名稱看不出用途（如 `const k = "x9Qm..."`）：不在規則內，不阻擋，但若上下文明顯是金鑰，仍可提醒使用者。

## 5. 警告時怎麼寫

- 只列檔名與**大約行號**（新檔行號取自 diff 區塊標頭 `@@ -a,b +c,d @@` 的 `c`，往下數）。
- **不要複製疑似金鑰的內容**到回覆中。
- 處置建議：`git restore --staged <file>` 移出暫存區；若該金鑰曾被提交或推送，視為已外洩並重新產生。

## 6. 限制（請如實告知使用者）

這份規則能擋下常見格式，但不等同完整的金鑰掃描工具，無法保證涵蓋所有種類。若使用者的儲存庫已有 pre-commit hook、gitleaks 或 GitHub push protection，它們會在提交 / 推送時照常執行，才是強制層。
