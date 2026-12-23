# 範例：由 10 項審查結果規劃 Commit

輸入：一份審查報告，共 10 項（Required 3、Recommended 6、Not Required 1），位置集中在 `popular.py`、`spec.md`、`popular_article.py`。審查中有一項待決策取捨（`//` 前綴：方案 A 保留重複斜線相容／方案 B 嚴格拒絕），使用者已於前面對話選擇**方案 A**。

Not Required 的一項依規則排除，且不在輸出中列出；輸出也不出現任何編號或工具名稱。

## Commit 規劃總覽

| Commit | 建議標題 | 涵蓋問題 | 分組依據 | 建議順序 |
|---|---|---|---|---|
| 1 | `fix(popular): 統一 // 前綴與完整 URL 的拒絕規則` | 規格條文與範例對 `//` 矛盾；無點號主機規則未記載；編碼完整 URL 繞過檢查 | 同一根本原因：拒絕邊界未明確界定 | 先做（Commit 2 修改同一函式） |
| 2 | `fix(popular): 修正路徑正規化的解析與解碼順序` | `;params` 被剝除；`%3F`／`%23` 被還原 | 同一函式的解析／解碼流程 | Commit 1 之後 |
| 3 | `fix(popular): 避免錯誤訊息洩漏憑證與控制字元` | 例外訊息含完整 URL；錯誤訊息未跳脫控制字元 | 同為錯誤訊息輸出安全 | 獨立 |
| 4 | `fix(popular): 為 API 回應加上大小上限` | 回應無上限緩衝 | 資源防護，與訊息輸出目的不同 | 獨立 |
| 5 | `feat(models): 驗證 PopularArticle 路徑為 canonical 格式` | 模型未驗證路徑格式 | 不同模組、不同目的 | 獨立 |

## Agent 修正指令（節錄 Commit 1 與 Commit 3）

````markdown
# Commit 1：統一 `//` 前綴與完整 URL 的拒絕規則

## 修正目標
消除規格條文、規格範例與實作對 `//` 前綴及完整 URL 的處理不一致，並補上以編碼形式繞過檢查的情況。

## 問題原因
- **規格條文與範例矛盾（Required，成立）**：條文要求拒絕含 `//` 前綴的完整 URL，但範例與現有測試要求接受 `//Other//Tool/...` 並正規化為單斜線路徑。
- **無點號主機規則未記載（Required，成立）**：實作只在 `netloc` 含 `.` 時才拒絕 `//...`，此規則未見於規格；`//localhost/...` 與 `//Other//...` 的 `netloc` 都不含 `.`，需由規格明確界定。
- **編碼完整 URL 繞過檢查（Required，部分成立）**：`https%3A//evil.com/AI/post/` 因 scheme 檢查早於解碼而通過，被正規化為 `/https:/evil.com/AI/post/`。「拒絕所有 authority」的作法會破壞規格範例，不採用。

## 涉及位置
- `src/github_profile/fetchers/popular.py`（約 L33–L42）：`normalize_popular_path` 的 scheme／netloc 檢查與 `unquote` 順序
- `docs/spectra/specs/fetch-popular-articles/spec.md`（約 L81–L92）：拒絕條文與範例表
- `tests/test_popular_fetcher.py`（約 L195、L210–L230）：涉及 `//` 前綴的測試

## 修改規劃
- 採用規則：`//` 開頭且首段含 `.` 者視為協定相對 URL 並拒絕；首段不含 `.` 者視為重複斜線路徑並摺疊。將此規則明文寫入規格條文，使條文、範例與實作一致。
- 在檢查 scheme 時，除原輸入外，也檢查解碼後的 scheme（例如 `urlsplit(unquote(text)).scheme`），攔截 `https%3A//...`；不要先對整段輸入全域解碼再切 query／fragment，以免 `%3F`／`%23` 被截斷。
- 不修改 `docs/spectra/changes/archive/` 下的封存快照。

## 驗證方式
- 補上 `https%3A//evil.com/AI/post/`、`https%3A%2F%2Fevil.com%2FAI%2Fpost%2F` 應回傳 `None` 的案例。
- 補上 `//localhost/AI/post/` 的明確斷言，使其與規格規則一致。
- 既有 `//Other//Tool/...` 案例維持通過。

## 注意
僅處理本指令涵蓋的問題，不擴大修改範圍；動手前請先以 Repository 現況確認上述位置與行為。
````

````markdown
# Commit 3：避免錯誤訊息洩漏憑證與控制字元

## 修正目標
讓 `PopularApiError` 訊息不包含 URL 內的憑證與 query，且遠端回傳內容中的控制字元不會原樣輸出。

## 問題原因
- **無效 JSON 例外訊息嵌入完整 `api_url`（Recommended，成立）**：`fetch_popular_articles` 為公開 API，呼叫端傳入含 userinfo 或 query 的 URL 時會寫入 traceback／log。預設 URL 無憑證，屬縱深防禦。
- **非 200 錯誤訊息未跳脫控制字元（Recommended，成立）**：直接嵌入遠端 `code`／`message`；同檔案 HTTP 200 業務錯誤的處理已使用 `!r`，兩處作法不一致。

## 涉及位置
- `src/github_profile/fetchers/popular.py`（約 L87）：Invalid JSON 例外訊息
- `src/github_profile/fetchers/popular.py`（約 L62–L68）：`_build_api_error_message`
- `src/github_profile/fetchers/popular.py`（約 L95–L97）：已使用 `!r` 的對照寫法

## 修改規劃
- 以 `urlsplit`／`urlunsplit` 組出僅含 scheme、host（含 port）與 path 的字串用於錯誤訊息，移除 userinfo、query、fragment。
- `_build_api_error_message` 中的 `code`／`message` 改為與第 95–97 行一致的 `!r` 寫法。

## 驗證方式
- 傳入 `https://user:secret@example.com/api?token=abc` 且回傳無效 JSON 時，例外訊息不含 `secret` 與 `token=abc`。
- 遠端回傳 `{"code": "ERR\nFAKE", "message": "bad\r\nline"}` 時，例外訊息不含原始換行字元。
- 既有非 200 測試仍通過。

## 注意
僅處理本指令涵蓋的問題，不擴大修改範圍；動手前請先以 Repository 現況確認上述位置與行為。
````

（Commit 2、4、5 依相同方式撰寫。）

## 範例重點

- Commit 4 與 Commit 3 同在 `popular.py`，但目的不同（資源上限 vs. 訊息輸出），因此分開。
- 審查的處理建議與驗證建議在現況下合理，所以直接採用，不重新設計。
- 方案 A 為使用者已選擇，指令中直接寫成既定規則。
- 指令中沒有編號、工具名稱；輸出也沒有「未納入項目」。
