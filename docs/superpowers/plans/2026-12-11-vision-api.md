# EmuLens Vision API (Milestone 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 扩展 FastAPI 接口与统一错误结构，接入调度器实现批量与异步任务。

**Architecture:** 在 `ocr_server.py` 内增加 `ApiError`、异常处理器、请求模型与新路由；任务通过 `get_scheduler()` 提交/查询。

**Tech Stack:** FastAPI、Pydantic、TestClient、pytest。

**Spec:** `docs/superpowers/specs/2026-12-11-vision-api-design.md`

## Global Constraints

- 不新增依赖；默认仅 127.0.0.1。
- 错误响应固定结构，含 `schema_version` 与 `error.code`。
- 上传上限 20MB，超限 413。
- 复用调度器单例，不新建线程池。
- 验证：`uv run pytest`、`uvx ruff check .`。

## Review Focus

- 空上传文件：400 `INVALID_REQUEST`。
- 超过上限：413，且不得继续读入完整文件。
- 任务不存在：404 `INVALID_REQUEST`。
- 任务失败：409 `TASK_FAILED`，消息来自任务 `error`。
- 批量 serial 为空：422/400 明确错误，不提交空批次。

---

### Task 1: 错误结构与上传限制

**Files:**
- Modify: `src/emulens/ocr_server.py`
- Test: `tests/unit/test_ocr_server.py`

**Interfaces:**
- Produces: `ApiError(status_code, code, message)`；错误 JSON `{schema_version, status:"error", error:{code,message}}`；`MAX_UPLOAD_BYTES`。

- [x] **Step 1: 写失败测试**

`POST /ocr` 上传超限（monkeypatch `MAX_UPLOAD_BYTES=4`，发送 5 字节）→ 413，`error.code == "INVALID_REQUEST"`。上传空文件 → 400 同结构。

- [x] **Step 2: 实现**

读取时 `await file.read(MAX_UPLOAD_BYTES + 1)`；超限抛 `ApiError(413, "INVALID_REQUEST", "上传文件超过大小上限")`；注册 `ApiError` 与 `HTTPException` 处理器输出统一 JSON；把现有 `HTTPException` 改为 `ApiError`。

- [x] **Step 3: 运行**

Run: `uv run pytest tests/unit/test_ocr_server.py -q`
Expected: PASS。

### Task 2: 截图与批量/任务接口

**Files:**
- Modify: `src/emulens/ocr_server.py`
- Modify: `src/emulens/scheduler/__init__.py`（`get_scheduler()` 单例）
- Test: `tests/unit/test_ocr_server.py`

**Interfaces:**
- Produces: `get_scheduler() -> TaskScheduler`；`POST /devices/{serial}/capture`；`POST /ocr/batch`；`POST /tasks`；`GET /tasks/{task_id}`；`GET /results/{task_id}`。

- [x] **Step 1: 写失败测试**

monkeypatch `server.capture_screenshot` → 200 且含 path；`server.submit_batch` → 返回 task_ids；`server.get_scheduler` 返回 stub：`get(task_id)` 返回 `{status:"running"}` → `/results` 202；`success` → 200；`failed` → 409 `TASK_FAILED`；不存在 → 404。

- [x] **Step 2: 实现路由与调度器单例**

`get_scheduler()` 双重检查 + 锁；`/ocr/batch` 校验非空 serials；`/tasks` 校验 type 与必填字段；`/results` 按状态返回。

- [x] **Step 3: 运行全量**

Run: `uv run pytest -q && uvx ruff check .`
Expected: 全绿。

### Task 3: 示例与文档

**Files:**
- Create: `examples/api_client.py`
- Create: `docs/api.md`
- Modify: `README.md`、`AGENTS.md`、`ROADMAP.md`

- [x] **Step 1: 示例**

`examples/api_client.py`：上传图片、查询设备、提交批量任务并轮询结果（标准库 `urllib` 或 httpx）。

- [x] **Step 2: 文档**

`docs/api.md` 列出端点、请求体、错误码；README 增加批量/任务示例；ROADMAP 第五批勾选。

- [x] **Step 3: 手动验证**

Run: `uv run emulens-server`（另一终端 curl `/health`、`/devices`、`/ocr`）。
Expected: 200 与标准结构。