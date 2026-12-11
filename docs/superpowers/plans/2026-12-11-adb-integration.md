# EmuLens ADB Integration (Milestone 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 增加设备详情读取、多设备批量截图与故障隔离，并暴露到 CLI/HTTP/MCP。

**Architecture:** 在 `adb_capture` 增加纯函数（解析、批量），`EmulatorManager` 负责校验与组合；入口层复用现有模块，不拆分 device 子包。

**Tech Stack:** Python 3.12、adb subprocess、FastAPI、FastMCP、pytest。

**Spec:** `docs/superpowers/specs/2026-12-11-adb-integration-design.md`

## Global Constraints

- 不新增依赖；所有 ADB 调用必须有超时。
- 截图写入 `output/captures/`；serial 文件名安全化。
- 批量截图逐台返回结果，单台失败不抛出。
- 错误信息中文；错误类型 `RuntimeError`。
- 验证：`uv run pytest`、`uvx ruff check .`；涉及真实设备时手动执行 CLI。

## Review Focus

- `getprop` 输出含空值或缺失键：字段应为 `None`，不得抛 `KeyError`。
- `wm size` 输出含 `Override size`：只取 `Physical size`。
- 批量列表中某台离线：该项 `status="error"`，其余仍成功。
- serial 含 `:`（TCP/IP）与 `/`：文件名不得产生非法路径。
- 空设备列表：返回 `[]`，不报错。

---

### Task 1: 设备信息解析

**Files:**
- Modify: `src/emulens/adb_capture.py`
- Test: `tests/unit/test_adb_capture.py`

**Interfaces:**
- Produces: `get_device_info(serial: str) -> dict[str, str | None]`；键 `serial`、`model`、`android_version`、`sdk`、`resolution`。

- [x] **Step 1: 写失败测试**

mock `subprocess.run`：`getprop` 返回 `[ro.product.model]: [Pixel 8]\n[ro.build.version.release]: [15]\n[ro.build.version.sdk]: [35]\n`，`wm size` 返回 `Physical size: 1080x2400\nOverride size: 720x1600\n`。断言结果为 `{"serial": "emulator-5554", "model": "Pixel 8", "android_version": "15", "sdk": "35", "resolution": "1080x2400"}`。

Run: `uv run pytest tests/unit/test_adb_capture.py -q`
Expected: FAIL (`ImportError: get_device_info`)。

- [x] **Step 2: 实现解析**

`_parse_getprop(output: bytes) -> dict[str, str]` 用正则解析 `[key]: [value]`；`get_device_info` 依次执行 `getprop` 与 `wm size`，缺失字段返回 `None`，`resolution` 只取 `Physical size`。设备离线时 `_run_adb` 抛出的 `RuntimeError` 直接向上传播。

- [x] **Step 3: 运行**

Run: `uv run pytest tests/unit/test_adb_capture.py -q`
Expected: PASS。

### Task 2: 批量截图与故障隔离

**Files:**
- Modify: `src/emulens/adb_capture.py`
- Test: `tests/unit/test_adb_capture.py`

**Interfaces:**
- Produces: `capture_screenshots(serials: list[str], output_dir: str | Path = "output/captures", timeout: int = 30) -> list[dict]`；元素 `{serial, status, path}` 或 `{serial, status, error}`。

- [x] **Step 1: 写失败测试**

mock `capture_screenshot`（或 subprocess）：`emulator-5554` 成功返回 PNG，`192.168.1.2:5555` 抛 `RuntimeError`。断言结果两项：成功项 `status="success"` 且文件名为 `192.168.1.2_5555.png` 的同类安全名；失败项 `status="error"` 且含错误文本。再测试空列表返回 `[]`。

- [x] **Step 2: 实现**

`_safe_serial(serial)` 替换非 `[A-Za-z0-9._-]` 字符；逐台 `try/except Exception`，成功记录 `path`，失败记录 `error`；不向外抛。

- [x] **Step 3: 运行**

Run: `uv run pytest tests/unit/test_adb_capture.py -q`
Expected: PASS。

### Task 3: EmulatorManager 组合

**Files:**
- Modify: `src/emulens/emulator_manager.py`
- Test: `tests/unit/test_emulator_manager.py`

**Interfaces:**
- Produces: `info(serial) -> dict`（先 `require_device`）；`capture_many(serials=None, output_dir="output/captures") -> list[dict]`（默认取所有在线设备）。

- [x] **Step 1: 写失败测试**

monkeypatch `emulens.emulator_manager.list_devices` 与 `get_device_info`：`info` 对离线 serial 抛 `RuntimeError`；`capture_many()` 默认使用在线 serial 列表；显式 serial 列表原样传入。

- [x] **Step 2: 实现并运行**

Run: `uv run pytest tests/unit/test_emulator_manager.py -q`
Expected: PASS。

### Task 4: CLI 与 HTTP/MCP 入口

**Files:**
- Modify: `src/emulens/adb_capture.py`（`main`）
- Modify: `src/emulens/ocr_server.py`
- Modify: `src/emulens/mcp_server.py`
- Test: `tests/unit/test_ocr_server.py`

**Interfaces:**
- CLI: `--info SERIAL` 输出 JSON；`--all` 批量截图并逐台输出结果。
- HTTP: `GET /devices/{serial}` 返回设备信息；未连接 404。
- MCP: `get_device_info(serial)` 返回设备信息。

- [x] **Step 1: 写失败测试**

用 `fastapi.testclient.TestClient`，monkeypatch `emulens.ocr_server.get_device_info`：在线返回 200 与字段；`RuntimeError("设备未连接")` 返回 404。

Run: `uv run pytest tests/unit/test_ocr_server.py -q`
Expected: FAIL（路由不存在/404 断言不符）。

- [x] **Step 2: 实现入口**

CLI 增加 `--info`、`--all`；HTTP 路由调用 `get_device_info` 并映射 404；MCP 注册工具。保持现有 `--list`、`--serial` 行为。

- [x] **Step 3: 运行全量**

Run: `uv run pytest -q && uvx ruff check .`
Expected: 全绿，`All checks passed!`。

- [x] **Step 4: 手动验证（有设备时）**

Run: `uv run emulens-adb --list`
Expected: 至少一台 `device` 状态设备。
Run: `uv run emulens-adb --info <serial>`
Expected: JSON 含 model/resolution/android_version。
Run: `uv run emulens-adb --all`
Expected: `output/captures/` 下逐台 PNG，失败设备不影响其他项。

### Task 5: 文档同步

**Files:**
- Modify: `README.md`、`AGENTS.md`、`ROADMAP.md`、`docs/architecture.md`

- [x] **Step 1: 更新命令与代码地图**

README 增加 `--info`、`--all` 与 `GET /devices/{serial}`；AGENTS 更新 adb 模块职责与命令；ROADMAP §11 第三批按实际勾选；architecture 补充设备信息与批量截图说明。

- [x] **Step 2: 最终验证**

Run: `uv run pytest -q && uvx ruff check .`
Expected: 全绿。