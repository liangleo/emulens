# EmuLens MCP Server 设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

让 Claude Code 等 harness 通过 MCP 直接调用本机 OCR 与 ADB 能力。此前只能手写 HTTP 请求或命令行调用，Agent 接入成本高；MCP 把能力变成可发现、可调用的工具。

## 目标

- 提供 stdio MCP 服务，暴露 `ocr_image(path)`、`adb_list_devices()`、`ocr_capture(serial)`。
- 复用 `OCREngine` 与 `adb_capture`，不复制业务逻辑。
- 项目内通过 `.mcp.json` 注册，打开仓库即可使用。

## 非目标

- 远程 SSE/HTTP 传输与鉴权。
- 异步任务、批量识别、任务状态查询（属于 ROADMAP Milestone 3/6）。
- 与 ROADMAP §2.6 的完整工具集（`find_text`、`ocr_batch` 等）一次对齐。

## 约束

- Python 3.12，依赖 `mcp` SDK；不引入额外服务。
- 仅本机 stdio，默认不暴露网络端口。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. FastMCP | `mcp.server.fastmcp`，装饰器定义工具，默认 stdio | **选用**：最少代码，符合官方 SDK |
| B. 手写 JSON-RPC stdio | 自行处理 initialize/tools 协议 | 拒绝：重复实现 SDK |
| C. 桥接现有 FastAPI | MCP 进程转发到 HTTP 服务 | 拒绝：多一个常驻进程与端口 |

## 已定决策

- 使用 `FastMCP("paddleocr")`，`mcp.run()` 默认 stdio。
- 工具直接调用 `get_ocr_engine().predict()` 与 `adb_capture` 公开函数。
- 截图识别把 `device={"serial": serial}` 写入标准结果。
- MCP 返回完整标准结果（不含 provider 原始 payload），控制上下文体积。
- 注册方式：`.mcp.json` 中 `uv run emulens-mcp`。

## 留给实现者

- 远程传输、工具命名与 ROADMAP 对齐、批量工具，在对应里程碑再设计。