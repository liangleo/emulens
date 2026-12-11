# EmuLens Multi-Device OCR（Milestone 3）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

把「逐台调用」升级为统一任务调度：多设备提交、有界队列、单 worker 串行推理、任务状态与统计。ADB 采集与 OCR 推理保持解耦，避免多个 PaddleOCR 实例同时占用内存。

## 目标

- 有界任务队列，队列满时明确拒绝（不无限堆积）。
- 默认单 worker 串行执行，worker 数可配置。
- 任务状态：`queued / running / success / failed / cancelled`。
- 任务 ID、状态查询、结果获取、等待接口。
- 失败重试：ADB/运行期错误可重试，输入类错误（`ValueError`、`FileNotFoundError`）不重试。
- 批量提交多设备截图+识别任务，单台失败不影响其他任务。
- 统计：总数、成功/失败、平均与 P95 耗时、失败率、按设备汇总。

## 非目标

- 结果缓存：按 ROADMAP，等基准测试证明需要后再引入。
- 运行中任务的强制取消（仅支持取消排队中任务）。
- 进程池/多进程推理（基准测试后再决定）。
- HTTP 接口（Milestone 4 暴露）。

## 约束

- 不新增依赖，使用 `queue` + `threading`。
- 单进程；调度器线程为 daemon，提供 `shutdown()` 供测试与服务退出。
- 任务结果中的 `task_id` 统一为调度器 ID。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 线程 + 有界队列 | 单进程、单 worker 串行推理，满足里程碑 | **选用** |
| B. `concurrent.futures` | 代码更少 | 拒绝：难做有界拒绝与状态流转 |
| C. 引入 RQ/Celery | 分布式任务 | 拒绝：过早复杂化 |

## 已定决策

- `TaskScheduler(workers=1, max_queue_size=100)`；`submit(kind, fn, device=None, max_retries=1) -> task_id`。
- worker 执行前检查取消状态；执行后写入 `result`/`error`、`attempts`、`duration_ms`。
- 重试判定：`ValueError`/`FileNotFoundError` 不重试；其余 `RuntimeError`/`TimeoutError`/`OSError` 可重试，次数由 `max_retries` 控制。
- 结果若为 dict，覆盖 `task_id` 为调度器 ID。
- 便捷函数：`submit_ocr(image)`、`submit_device_ocr(serial)`、`submit_batch(serials)`。
- 统计接口 `stats()` 返回整体与按 serial 的汇总。

## 接口

```python
TaskScheduler(workers=1, max_queue_size=100)
.submit(kind, fn, *, device=None, max_retries=1) -> str
.get(task_id) -> dict
.result(task_id) -> Any
.wait(task_id, timeout=None) -> dict
.cancel(task_id) -> bool
.stats() -> dict
.shutdown() -> None
```

## 留给实现者

- 多进程 worker、任务级超时、结果缓存：基准测试后决定。