## 1. 套件設定與開發依賴

- [x] 1.1 修改 `pyproject.toml`：將 `description` 更新為實際專案描述；依「開發依賴與 Runtime 依賴分離」與「工具設定集中於 `pyproject.toml`」設計，維持 `dependencies = []`、新增 `[dependency-groups]` `dev`（包含 `ruff` 與 `pytest`）、設定 `[tool.ruff]`（`target-version = "py314"`、落實「型別檢查策略」啟用 `UP` 等規則及 Format 設定）以及 `[tool.pytest.ini_options]`（`testpaths = ["tests"]`）；verification: 檢查 `pyproject.toml` 包含上述區塊且無 TOML 語法錯誤。
- [x] 1.2 [after: 1.1] 更新 `uv.lock` 與本地虛擬環境：執行 `uv lock` 與 `uv sync` 安裝 `ruff` 與 `pytest`；verification: 執行 `uv lock --check`、`uv sync --check`、`uv run ruff --version` 與 `uv run pytest --version` 均回傳 exit code 0。

## 2. 基礎測試與品質驗證

- [x] 2.1 [after: 1.2] 新增 `tests/test_cli.py`：建立套件匯入與 `github_profile.main()` CLI 輸出行為（輸出 `Hello from github-profile!`）的煙霧測試；verification: 執行 `uv run pytest` 收集至少 1 個測試案例並全數通過。
- [x] 2.2 [after: 2.1] 執行全專案本地品質與建置檢查：確認現有 `src/` 與 `tests/` 程式碼符合 Ruff 規範；verification: 依序執行 `uv run ruff check`、`uv run ruff format --check`、`uv run pytest` 均回傳 exit code 0。

## 3. Foundation CI Workflow

- [x] 3.1 [after: 1.2] 新增 `.github/workflows/ci.yml`：依「Foundation CI 與資料更新 Workflow 職責分離」設計，僅負責品質與建置檢查（不包含排程或資料寫入邏輯），配置於 `push` 與 `pull_request` 觸發、最小權限 `permissions: contents: read`、使用 `astral-sh/setup-uv`（啟用 cache 與 `.python-version`），依序執行 `uv sync --locked`、`uv run ruff check`、`uv run ruff format --check`、`uv run pytest`；verification: 檢視 `.github/workflows/ci.yml` 確認語法與指令與本地品質檢查完全一致。