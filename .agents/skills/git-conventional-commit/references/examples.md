# Commit Message 範例

## 正例

**1. 單純功能新增**
```
feat(auth): 新增 Google OAuth 登入流程
```

**2. 含 body 的複雜變更**（說明跨檔案的各自意圖）
```
refactor(api): 拆分使用者資料存取層為獨立模組

- 將原本散落在 controller 層的資料庫查詢邏輯集中到 UserRepository
- 新增介面定義以便未來切換資料庫實作
- 更新相關單元測試以反映新的架構
```

**3. 只改文件**
```
docs: 更新 README 安裝說明步驟
```

**4. CI 設定**
```
ci: 升級 GitHub Actions 的 Node.js 版本至 20
```

**5. 相依套件升級**
```
chore(deps): 升級 eslint 至 v9 並調整對應設定
```

**6. 破壞性變更（標題 `!` 與 footer `BREAKING CHANGE:` 並用）**
```
feat(api)!: 移除舊版 v1 端點

BREAKING CHANGE: 所有 /v1/* 路由已停用，請改用 /v2/*
```

**7. revert 附 Refs footer**
```
revert: 還原購物車結帳流程變更

Refs: 676104e, a215868
```

**8. 多個 footer（連續排列）**
```
fix: 修正請求競爭條件導致的資料錯誤

新增 request ID 機制以確保只處理最新回應，移除已過時的 timeout 策略。

Reviewed-by: Alice
Refs: #456
```

**9. 主旨與 body 含反引號、`$`、反斜線**（用檔案提交時原樣保留；這是不能用 `-m` 的原因）
```
fix(auth): 修正 `useAuth` 在 $HOME 路徑下的錯誤

- 呼叫 `refresh()` 後 $TOKEN_TTL 未重設
- 路徑 C:\Users\me 與 "引號" 保留
```

**10. 移除寫死的金鑰**（改讀環境變數；刪除行不會觸發敏感資訊阻擋）
```
security(config): 改由環境變數讀取 API 金鑰
```

## 反例

| 錯誤訊息 | 問題 | 修正 |
|---|---|---|
| `feat: add login` | 整句英文 | `feat: 新增登入功能` |
| `新增登入功能` | 缺 type | `feat: 新增登入功能` |
| `feat: 新增登入功能。` | 句號結尾 | `feat: 新增登入功能` |
| `fix(Auth): 修正登入` | scope 大寫 | `fix(auth): 修正登入` |
| `update code` | 英文且沒有資訊量 | `fix(api): 修正分頁參數未驗證的錯誤` |
| `feat:新增登入` | 冒號後缺空格 | `feat: 新增登入` |
| `style: 調整按鈕顏色` | 外觀改變屬於 feat / fix，不是 style | `feat(ui): 調整主要按鈕為品牌色` |
| `feat: 新增登入、修正分頁並更新相依套件` | 塞入多種性質的變更 | 詢問是否拆成多個 commit；不拆則取 `feat` 並把其餘寫進 body |
| `feat: 新增登入功能\n- 缺空行` | 標題後沒有空行 | 標題與 body 之間空一行 |
| `feat: 新增登入 - 細節一 - 細節二`（條列擠在同一行） | 條列未各自獨立一行 | 每個 `- ` 項目獨立一行 |
| `feat: 添加登录功能` | 簡體中文 | `feat: 新增登入功能` |
| `feat(api)!: 移除舊版 v1 端點`（無 footer） | 破壞性變更只有 `!`，缺 footer | 補上 `BREAKING CHANGE: <說明>` |
| `feat(api): 移除舊版 v1 端點` + footer `BREAKING CHANGE:`（標題無 `!`） | 破壞性變更只有 footer，缺 `!` | 標題加 `!` |
| `feat: ????` | 中文在傳遞中被轉成 `?`（編碼事故） | 預檢會擋下；改用檔案工具以 UTF-8 重寫 |
| `feat(auth): 新增令牌刷新` | 偏中國大陸用語 | `feat(auth): 新增權杖刷新` |

## 提交流程範例（含決策點）

**情境 A：暫存了 `src/auth/login.ts` 與 `src/auth/types.ts`，新增 Google OAuth 登入與 `OAuthProvider` 型別**
1. `git diff --staged --quiet` 退出碼 1 → 有暫存。
2. 檔名皆非敏感；diff 新增行含 `token: string`，無字串字面值 → 不阻擋。
3. 兩個檔案同屬登入功能 → 單一 `feat`，scope `auth`；變更跨兩檔，加 body 說明各自作用。
4. 寫檔 → 預檢通過 → `git commit -F` → 回報。

**情境 B：暫存了 `.env`**
→ 檔名命中，終止並輸出安全警告，**不讀內容、不提交**。

**情境 C：同時暫存「新增匯出功能」與「修正日期解析 bug」**
→ 兩種性質。不提交；說明建議拆成 `feat` 與 `fix` 兩個 commit，詢問使用者。使用者說「直接提交」→ 取 `feat`，body 補一行說明順帶修正的 bug。

**情境 D：沒有暫存任何檔案**
→ `git diff --staged --quiet` 退出碼 0 → 輸出無暫存警告，終止。

**情境 E：`.git` 不可寫（例如 Codex 的 `workspace-write`）**
→ 探測輸出 `GIT_DIR_DENIED` → 模式 B：照常做敏感檢查（直接讀 stdout 的 diff）、依內容撰寫訊息並對照 message-spec 的檢查清單，但**不寫任何檔案、不執行 `git commit`**，只回傳訊息：

````
feat(auth): 新增 Google OAuth 登入流程

- 於 login.ts 新增 loginWithGoogle，以授權碼換取登入結果
- 於 types.ts 新增 OAuthProvider 型別
````

**情境 F：探測通過，但 `git commit` 回報 `Unable to create '.../.git/index.lock'`**
→ 寫入類錯誤，改走模式 B：不重試、不要求提升權限，回傳同一份訊息。
