# EmuLens Multi-Device OCR (Milestone 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 提供有界队列、单 worker 调度、任务状态/结果/统计与批量设备 OCR。

**Architecture:** `TaskScheduler` 用 `queue.Queue` + daemon 线程；任务以闭包提交，worker 串行执行、按异常类型重试；便捷函数封装 OCR 与截图识别。

**Tech Stack:** Python 3.12、`queue`、`threading`、pytest。

**Spec:** `docs/superpowers/specs/2026-12-11-multi-device-scheduler-design.md`

## Global Constraints

- 不新增依赖；单进程。
- 队列有界，满时抛 `RuntimeError("任务队列已满")`。
- 状态固定：`queued`、`running`、`success`、`failed`、`cancelled`。
- 输入类异常（`ValueError`、`FileNotFoundError`）不重试。
- 验证：`uv run pytest`、`uvx ruff check .`。

## Review Focus

- 队列满：提交失败不得留下半成品任务记录。
- 取消排队任务：worker 取到后必须跳过，不得执行。
- 重试计数：`attempts` 等于实际执行次数。
- 单任务失败：其他任务继续执行，队列不阻塞。
- P95 计算：样本为空时返回 `None`，不得除零。

---

### Task 1: 任务模型与调度器

**Files:**
- Create: `src/emulens/scheduler/__init__.py`、`src/emulens/scheduler/scheduler.py`
- Test: `tests/unit/test_scheduler.py`

**Interfaces:**
- Produces: `TaskScheduler(workers=1, max_queue_size=100)`；`submit(kind, fn, *, device=None, max_retries=1) -> str`；`get(task_id) -> dict`；`wait(task_id, timeout=None) -> dict`；`cancel(task_id) -> bool`；`stats() -> dict`；`shutdown() -> None`。

- [x] **Step 1: 写失败测试**

```python
def test_submit_runs_task_and_returns_result(scheduler):
    task_id = scheduler.submit("ocr", lambda: {"texts": ["ok"]})
    task = scheduler.wait(task_id, timeout=2)
    assert task["status"] == "success"
    assert task["result"]["texts"] == ["ok"]
    assert task["result"]["task_id"] == task_id
```

另写：重试成功（`RuntimeError` 两次后成功，`max_retries=1` → `attempts == 2`）、`ValueError` 不重试、队列满拒绝、取消排队任务、失败隔离、`stats()` 汇总。

- [x] **Step 2: 实现调度器**

`Task` dataclass（含 `threading.Event`）；worker 循环取任务，执行前检查取消；异常处理决定重试；完成后写状态、时间、耗时并 set Event。`stats()` 计算 avg/p95/失败率/按设备汇总。

- [x] **Step 3: 运行**

Run: `uv run pytest tests/unit/test_scheduler.py -q`
Expected: PASS。

### Task 2: 便利提交函数

**Files:**
- Create: `src/emulens/scheduler/operations.py`
- Test: `tests/unit/test_scheduler.py`

**Interfaces:**
- Produces: `submit_ocr(scheduler, image, *, device=None) -> str`；`submit_device_ocr(scheduler, serial) -> str`；`submit_batch(scheduler, serials) -> list[str]`。

- [x] **Step 1: 写失败测试**

monkeypatch `operations.get_ocr_engine` 与 `operations.capture_screenshot`：断言 `submit_ocr` 结果来自 `predict`；`submit_device_ocr` 先截图再 `predict(..., device={"serial": serial})`；`submit_batch` 返回数量等于 serial 数。

- [x] **Step 2: 实现**

闭包调用现有公开函数；`submit_device_ocr` 截图写 `output/captures/{safe_serial}.png`（复用 `_safe_serial`），`max_retries=2`。

- [x] **Step 3: 运行全量**

Run: `uv run pytest -q && uvx ruff check .`
Expected: 全绿。

### Task 3: 基准测试与文档

**Files:**
- Create: `scripts/benchmark.py`
- Modify: `README.md`、`AGENTS.md`、`ROADMAP.md`、`docs/architecture.md`

- [x] **Step 1: 基准脚本**

`scripts/benchmark.py`：列出在线设备，提交截图+OCR 任务并等待，输出每台耗时与总耗时 JSON；无设备时提示并退出。

- [x] **Step 2: 真实验证**

Run: `uv run python scripts/benchmark.py`
Expected: 5 台设备全部完成，输出汇总；记录单台与总耗时。

- [x] **Step 3: 文档**

README/AGENTS 增加调度器用法；ROADMAP 第四批勾选（结果缓存保持未做）；architecture 增加调度层说明与图。