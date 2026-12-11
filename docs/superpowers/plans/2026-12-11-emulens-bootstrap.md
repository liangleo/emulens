# EmuLens Bootstrap & 目录重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把根目录脚本项目迁移为可安装的 `emulens` 包，建立测试与文档基线。

**Architecture:** src 布局（`src/emulens/`）+ hatchling + console scripts；根目录只保留项目级配置；测试分单元与集成。

**Tech Stack:** Python 3.12、uv、hatchling、pytest、ruff。

**Spec:** `docs/superpowers/specs/2026-12-11-emulens-bootstrap-design.md`

## Global Constraints

- 包名 `emulens`，版本 `0.1.0`，Python `>=3.12,<3.13`。
- 依赖版本保持：`paddlepaddle==3.2.0`、`paddleocr==3.8.0`。
- 模块逻辑不改写，只移动与改导入。
- 新增入口一律 console script，不在根目录放脚本。
- 本计划为事后补写；仓库尚无提交，提交步骤未执行。

## Review Focus

- 旧导入 `from src.*` 残留：任何残留都会在 `uv sync` 后运行时报 `ModuleNotFoundError`。
- editable 安装后 `emulens` 可导入：`uv run python -c "import emulens"`。
- `test.png` 移动后文档与测试仍引用正确路径。
- `scripts/setup.sh` 从子目录执行时仍能定位仓库根。
- `.gitignore` 不得把测试样例或 `models/.gitkeep` 排除。

---

### Task 1: 包迁移

**Files:**
- Create: `src/emulens/__init__.py`
- Move: `src/{adb_capture,emulator_manager,image_processor,ocr_engine,ocr_server,mcp_server}.py` → `src/emulens/`
- Move: `test_ocr.py` → `src/emulens/cli.py`
- Delete: `src/__init__.py`

**Interfaces:**
- Produces: 模块路径 `emulens.adb_capture`、`emulens.emulator_manager`、`emulens.image_processor`、`emulens.ocr_engine`、`emulens.ocr_server`、`emulens.mcp_server`、`emulens.cli`；`cli.main()` 接收必填位置参数 `image`。

- [x] **Step 1: 移动文件**

用 `mkdir -p src/emulens && mv ...` 完成；`cli.py` 的 `image` 参数去掉 `nargs="?"` 与默认值。

- [x] **Step 2: 改导入**

`emulator_manager`、`ocr_server`、`mcp_server`、`cli` 中 `from src.x` 改为 `from emulens.x`；`ocr_server` 增加 `main()`（`uvicorn.run("emulens.ocr_server:app")`）。

### Task 2: 打包配置

**Files:**
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: 入口 `emulens-ocr`、`emulens-adb`、`emulens-server`、`emulens-mcp`。

- [x] **Step 1: 写 pyproject**

`name = "emulens"`；移除 `[tool.uv] package = false`；增加 `[build-system]`（hatchling）、`[tool.hatch.build.targets.wheel] packages = ["src/emulens"]`、`[project.scripts]`、`[dependency-groups] dev = ["pytest>=8,<9"]`、pytest `testpaths` 与 integration marker。

- [x] **Step 2: 安装验证**

Run: `uv sync && uv run python -c "import emulens; print(emulens.__file__)"`
Expected: 指向 `src/emulens/__init__.py`。

### Task 3: 样例与脚本迁移

**Files:**
- Move: `test.png` → `tests/fixtures/test.png`
- Move: `setup.sh` → `scripts/setup.sh`
- Modify: `.mcp.json`、`README.md`、`.gitignore`

**Interfaces:**
- Consumes: 新入口命令。
- Produces: 文档中的命令全部指向 console scripts 与新样例路径。

- [x] **Step 1: 移动并修正路径**

`setup.sh` 中 `cd "$(dirname "$0")/.."`；README 中 `test_ocr.py`、`src.*`、`test.png` 全部替换；`.mcp.json` 改为 `["run", "emulens-mcp"]`。

- [x] **Step 2: 校验脚本**

Run: `bash scripts/setup.sh`
Expected: 成功执行 `uv python pin 3.12`、`uv venv`、`uv sync`。

### Task 4: 测试骨架

**Files:**
- Create: `tests/unit/test_ocr_engine.py`、`tests/unit/test_adb_capture.py`
- Move: `tests/test_adb_capture.py` → `tests/unit/test_adb_capture.py`
- Create: `tests/integration/test_ocr_real.py`
- Modify: `pyproject.toml`（pytest marker）

**Interfaces:**
- Produces: `uv run pytest` 只跑 mock 单元测试；`EMULENS_RUN_OCR=1` 时运行真实模型测试。

- [x] **Step 1: 单元测试**

mock `PaddleOCR` 与 `subprocess.run`，覆盖结果解析、模型目录环境变量、缺失文件、PNG 魔数校验、ADB 缺失。

- [x] **Step 2: 集成测试**

真实模型识别 `tests/fixtures/test.png`，断言「怪物图鉴」「腐蚀枪手」「腐化虫后」存在；未设置 `EMULENS_RUN_OCR` 时 skip。

- [x] **Step 3: 运行**

Run: `uv run pytest -q`
Expected: 全绿，集成测试 skipped。
Run: `EMULENS_RUN_OCR=1 uv run pytest -q -m integration`
Expected: 1 passed。

### Task 5: 文档同步

**Files:**
- Modify: `README.md`、`AGENTS.md`、`ROADMAP.md`
- Create: `docs/architecture.md`

- [x] **Step 1: 更新命令与结构说明**

README 增加测试与 MCP 章节；AGENTS 更新代码地图、约定与陷阱；ROADMAP 入库。

- [x] **Step 2: 全量验证**

Run: `uv run pytest -q && uvx ruff check .`
Expected: 测试全绿，`All checks passed!`