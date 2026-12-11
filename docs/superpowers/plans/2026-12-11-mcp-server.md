# EmuLens MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 通过 stdio MCP 暴露本地 OCR 与 ADB 能力，供 Claude Code 等 harness 调用。

**Architecture:** FastMCP 单文件服务，工具直接调用 `get_ocr_engine().predict()` 与 `adb_capture` 公开函数；不做独立进程或 HTTP 桥接。

**Tech Stack:** Python 3.12、`mcp` SDK（FastMCP）、uv、PaddleOCR 3.8、adb。

**Spec:** `docs/superpowers/specs/2026-12-11-mcp-server-design.md`

## Global Constraints

- Python `>=3.12,<3.13`；依赖 `mcp>=1.0,<2`，不新增其他依赖。
- 传输仅 stdio；不监听网络端口，不加鉴权。
- 工具名固定：`ocr_image`、`adb_list_devices`、`ocr_capture`。
- 返回标准 `predict()` 结果，不包含 provider 原始 payload。
- 本计划为事后补写；仓库尚无提交，提交步骤未执行。

## Review Focus

- 图片路径不存在：应作为工具错误返回中文 `FileNotFoundError` 信息，而不是进程崩溃。
- serial 含 `:`：截图文件名必须替换为 `_`，否则路径非法。
- 无设备/ADB 不在 PATH：返回可读错误，不阻塞 MCP 服务。
- 首次 OCR 冷启动约 10s：客户端不得因默认超时中断。
- 同名工具并发调用：当前单例串行，不做并发保证。

---

### Task 1: MCP 服务与工具

**Files:**
- Modify: `pyproject.toml`（dependencies 增加 `mcp>=1.0,<2`，`[project.scripts]` 增加 `emulens-mcp`）
- Create: `src/emulens/mcp_server.py`
- Test: 无单元测试（薄封装），由 Task 3 端到端验证

**Interfaces:**
- Consumes: `emulens.ocr.get_ocr_engine() -> OCREngine`；`emulens.adb_capture.list_devices() -> list[dict[str, str]]`、`capture_screenshot(serial: str, output: str | Path) -> Path`
- Produces: `mcp`（`FastMCP("paddleocr")`）、`main() -> None`；工具 `ocr_image(path: str) -> dict`、`adb_list_devices() -> list[dict[str, str]]`、`ocr_capture(serial: str) -> dict`

- [x] **Step 1: 添加依赖与入口**

`dependencies` 增加 `"mcp>=1.0,<2"`；`[project.scripts]` 增加 `emulens-mcp = "emulens.mcp_server:main"`。

- [x] **Step 2: 实现服务**

`src/emulens/mcp_server.py` 创建 `FastMCP("paddleocr")`；`ocr_image` 调用 `get_ocr_engine().predict(path)`；`adb_list_devices` 返回 `list_devices()`；`ocr_capture` 先把截图写到 `output/{serial_下划线}_capture.png`，再带 `device={"serial": serial}` 调用 predict；`main()` 执行 `mcp.run()`。

- [x] **Step 3: 安装并确认入口**

Run: `uv sync && uv run emulens-mcp --help`
Expected: 进程启动（stdio 等待输入）；`uv run python -c "import emulens.mcp_server"` 无异常。

### Task 2: 项目级注册

**Files:**
- Create: `.mcp.json`

**Interfaces:**
- Consumes: `uv run emulens-mcp` 入口。
- Produces: MCP server 名 `paddleocr`。

- [x] **Step 1: 写入 `.mcp.json`**

```json
{
  "mcpServers": {
    "paddleocr": {
      "command": "uv",
      "args": ["run", "emulens-mcp"]
    }
  }
}
```

- [x] **Step 2: 校验 JSON**

Run: `python -c "import json; json.load(open('.mcp.json')); print('ok')"`
Expected: `ok`

### Task 3: 端到端验证

**Files:**
- Test: 临时脚本（不提交），使用 `mcp` 客户端 SDK

**Interfaces:**
- Consumes: stdio 服务与三个工具。

- [x] **Step 1: 握手并列出工具**

用 `mcp.client.stdio.stdio_client` 启动 `uv run emulens-mcp`，`initialize` 后 `list_tools()`。
Expected: `['ocr_image', 'adb_list_devices', 'ocr_capture']`

- [x] **Step 2: 真实图片调用**

Run: `call_tool("ocr_image", {"path": "tests/fixtures/test.png"})`
Expected: 返回标准结果，`texts` 含「怪物图鉴」，`duration_ms > 0`。

- [x] **Step 3: 无设备场景**

Run: `call_tool("adb_list_devices")`
Expected: 返回列表或可读中文错误，服务不退出。