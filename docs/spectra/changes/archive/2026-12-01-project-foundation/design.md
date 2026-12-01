## Context

目前專案處於 `uv init` 初始狀態：已具備標準 `src/` layout（`src/github_profile/__init__.py`）、`.python-version`（`3.14`）、`pyproject.toml`（`uv_build>=0.13.10,<0.14.0`、`requires-python = ">=3.14"`）與 `uv.lock`。然而，專案尚未配置開發品質工具（`ruff`、`pytest`）、`tests/` 目錄（與 `.spectra.yaml` 的 `tdd: true` 不符）以及 Foundation CI Workflow，導致無法進行自動化品質與測試驗證。

## Goals / Non-Goals

- **In Scope（Goals）**：
  - 在 `pyproject.toml` 加入 `[dependency-groups]` `dev`（`ruff`、`pytest`）並同步 `uv.lock`。
  - 在 `pyproject.toml` 集中定義 `[tool.ruff]` 與 `[tool.pytest.ini_options]`，確保本地與 CI 檢查一致。
  - 建立 `tests/test_cli.py` 基礎煙霧測試，確保 `pytest` 可正常收集並通過測試。
  - 建立 `.github/workflows/ci.yml`，於每次 `push` / `pull_request` 自動執行鎖檔同步、Lint、Format Check、測試與套件建置驗證。
- **Out of Scope（Non-Goals）**：
  - 不在此變更加入 Runtime 依賴（`httpx`、`feedparser`、`pydantic`、`jinja2`），留待業務功能提案納入。
  - 不在此變更引入獨立靜態型別檢查器（`mypy`、`pyright`、`ty`）。
  - 不預先建立空殼業務模組（`fetchers`、`models`、`storage`、`generator`）。
  - 不建立資料更新排程 Workflow（`.github/workflows/update-profile.yml`），亦不修改空白的 `README.md`（保留給後續 Profile 產出）。

## Decisions

### 1. 開發依賴與 Runtime 依賴分離
- **選擇**：使用 PEP 735 `[dependency-groups]` 的 `dev` 群組管理 `ruff` 與 `pytest`，維持 `project.dependencies = []`。
- **理由**：符合 `uv` 官方標準與「不為尚未實作的功能引入未使用依賴」原則，避免提前鎖定尚未使用的第三方套件版本。
- **替代方案**：預先將 `httpx`、`pydantic` 等加入 `dependencies`（已拒絕，避免污染初期鎖檔）。

### 2. 工具設定集中於 `pyproject.toml`
- **選擇**：將 `[tool.ruff]`（`target-version = "py314"`、規則涵蓋 `E`, `F`, `I`, `UP`, `B`）與 `[tool.pytest.ini_options]`（`testpaths = ["tests"]`）寫入 `pyproject.toml`。
- **理由**：`.vscode/` 已被 `.gitignore` 忽略，本地編輯器設定不會進版控；集中於 `pyproject.toml` 可確保本地與 CI 行為完全一致，且減少根目錄設定檔數量。
- **替代方案**：建立獨立 `ruff.toml` 或 `pytest.ini`（已拒絕，專案規模小無需分散設定）。

### 3. 型別檢查策略
- **選擇**：Foundation 階段不引入獨立 Type Checker，先透過 Ruff `UP`（pyupgrade）規則與 Python 3.14+ 原生型別標註維持型別品質。
- **理由**：目前僅有單一入口模組且無複雜資料模型，待 Pydantic Models 與 Fetchers 實作時再依需求評估是否導入。

### 4. Foundation CI 與資料更新 Workflow 職責分離
- **選擇**：建立專責品質檢查的 `.github/workflows/ci.yml`，採用 `astral-sh/setup-uv`（開啟 cache 與讀取 `.python-version`）、`permissions: contents: read`，並依序執行 `uv sync --locked`、`uv run ruff check`、`uv run ruff format --check`、`uv run pytest`。
- **理由**：CI 僅負責程式碼品質與建置驗證，不需寫入權限或排程邏輯；`--locked` 確保 CI 嚴格重現 `uv.lock` 環境。

## Implementation Contract

- **Capability-level observable behavior is unchanged**：`github_profile.main()` 仍維持既有輸出（`Hello from github-profile!`），未新增或修改任何業務能力。
- **可觀察的工具與建置行為**：
  - `uv lock --check` 與 `uv sync --check` 回傳 Exit Code 0。
  - `uv run ruff check` 與 `uv run ruff format --check` 回傳 Exit Code 0，無未格式化或 Lint 違規。
  - `uv run pytest` 至少收集並通過 1 個測試案例（避免 0 tests 導致 Exit Code 5）。
- **失敗模式**：
  - 若 `pyproject.toml` 與 `uv.lock` 不同步，CI 的 `uv sync --locked` 將立即失敗阻擋合併。
  - 若程式碼格式或 Lint 不符規範，`ruff check` / `ruff format --check` 回傳非零狀態碼。

## Risks / Trade-offs

- [未引入獨立 Type Checker，跨模組型別傳遞錯誤無法在 CI 自動攔截] -> Mitigation：於 Ruff 啟用 `UP` 等現代化規則，要求函式維持完整型別標註並搭配單元測試驗證，待業務模組建立後再視複雜度評估導入 `ty` / `mypy`。
- [Python 3.14+ 與部分第三方工具新版相容性風險] -> Mitigation：CI 透過 `.python-version` 與 `uv.lock` 鎖定環境並在 PR 時自動執行 `pytest` 及早發現相容性問題。

## Migration Plan

- 本次無資料遷移需求。
- 開發者拉取變更後執行 `uv sync` 即可取得 `ruff` 與 `pytest`。
- 若需回滾，還原 `pyproject.toml`、`uv.lock` 並移除 `tests/test_cli.py` 與 `.github/workflows/ci.yml` 即可。

## Open Questions

- 無（相關技術選型與 CI 範圍已於討論階段確認）。
