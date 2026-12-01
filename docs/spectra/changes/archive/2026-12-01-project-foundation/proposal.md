## Why

目前專案僅完成 `uv init` 初始骨架，缺少開發品質工具鏈（Ruff 與 Pytest 依賴及設定）、`tests/` 測試目錄（與 `.spectra.yaml` 的 `tdd: true` 設定不符）以及 GitHub Actions Foundation CI，導致無法在本地與 CI 環境中自動執行 Lint、Format 檢查、單元測試與打包驗證。為確保後續業務功能開發（如文章抓取、Pydantic 驗證、JSON 儲存與 README 生成）具備可重現、可驗證且一致的工程基礎，需先補齊 Project Foundation。

## What Changes

- **套件與開發依賴管理（`pyproject.toml`、`uv.lock`）**：
  - 更新 `pyproject.toml` 的 `description`（移除 `Add your description here` 佔位文字）。
  - 新增 `[dependency-groups]` 的 `dev` 群組，納入 `ruff` 與 `pytest`，並同步更新 `uv.lock`。
- **程式碼品質與測試工具設定（`pyproject.toml`）**：
  - 集中配置 `[tool.ruff]`（`target-version = "py314"`、標準格式化與現代化型別／語法 Lint 規則），確保本地與 CI 檢查一致。
  - 配置 `[tool.pytest.ini_options]`（指定 `testpaths = ["tests"]` 等基本設定）。
- **基礎測試架構（`tests/`）**：
  - 建立 `tests/` 目錄與基礎煙霧測試（Smoke Test），驗證套件匯入與 `github_profile.main()` CLI 入口行為，避免 `pytest` 因無測試案例而失敗（Exit Code 5）。
- **Foundation CI Workflow（`.github/workflows/ci.yml`）**：
  - 建立專責品質驗證的 CI Workflow，使用 `astral-sh/setup-uv`（搭配 cache）與 `uv sync --locked`，依序執行 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest`。

## Non-Goals (optional)

- 不在此階段預先加入 Runtime 依賴（`httpx`、`feedparser`、`pydantic`、`jinja2`），留待 `fetch-latest-articles` 等業務功能提案時再納入。
- 不在此階段引入獨立靜態型別檢查工具（`mypy`、`pyright`、`ty`），先以 Ruff（含 `UP` 現代化型別語法規則）與 Python 3.14+ 原生型別標註為主。
- 不預先建立尚未實作的空殼業務模組（如 `fetchers`、`models`、`storage`、`generator`）。
- 不建立正式資料排程更新 Workflow（`.github/workflows/update-profile.yml`）或修改空白的 `README.md`（保留給後續自動化 Profile 產出）。

## Impact

- Affected specs: none
- Affected code:
  - 根目錄設定檔：
    - Modified: `pyproject.toml`（更新 `description`、新增 `[dependency-groups].dev`、`[tool.ruff]`、`[tool.pytest.ini_options]`）
    - Modified: `uv.lock`（同步 `ruff` 與 `pytest` 及其傳遞依賴）
  - `tests/`（預估新增目錄）：
    - New (預估): `tests/test_cli.py`（驗證套件匯入與 `github-profile` CLI 入口點）
  - `.github/workflows/`（預估新增目錄）：
    - New (預估): `.github/workflows/ci.yml`（Foundation CI Workflow）
  - `src/`：無變更（維持既有 `src/github_profile/__init__.py`）
- Compatibility: no capability-level observable behavior changes；不影響既有資料遷移（目前無資料檔案）。主要風險為未引入獨立 Type Checker 時，跨模組型別錯誤需依賴單元測試與 IDE 檢查，待業務模組建立後可視需要再評估導入。
