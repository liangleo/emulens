# EmuLens Vision API（Milestone 4）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

把现有 4 个 HTTP 接口扩展为可编排的视觉 API：设备截图、批量识别、异步任务提交/查询、统一错误结构。内部复用 Milestone 3 的 `TaskScheduler`。

## 目标

- 统一错误响应：`schema_version`、`status: "error"`、`error{code,message}`。
- 新增接口：`POST /devices/{serial}/capture`、`POST /ocr/batch`、`POST /tasks`、`GET /tasks/{task_id}`、`GET /results/{task_id}`。
- 保留现有 `/health`、`/devices`、`/devices/{serial}`、`/ocr`、`/ocr/capture`。
- 上传大小上限 20MB（可配置常量），超限 413。
- 任务接口返回 `task_id`；结果未就绪返回 202，失败返回 409。
- 复用调度器单例，不再新建线程池。

## 非目标

- 认证/鉴权、HTTPS、多租户。
- 前端与 Web UI。
- 分布式队列。

## 约束

- 不新增依赖；Pydantic 由 FastAPI 提供。
- 默认仅监听 `127.0.0.1`。
- 错误码沿用 ROADMAP §5：`INVALID_REQUEST`、`IMAGE_NOT_FOUND`、`INVALID_IMAGE`、`OCR_FAILED`、`DEVICE_OFFLINE`、`ADB_TIMEOUT`，新增 `TASK_QUEUE_FULL`、`TASK_FAILED`。

## 已定决策

- `ApiError(status_code, code, message)` + 全局异常处理，输出统一 JSON。
- 调度器单例 `get_scheduler()` 放在 `emulens.scheduler`。
- `/tasks` 请求体：`{"type": "ocr_image"|"device_ocr", "image_path"?, "serial"?}`。
- `/ocr/batch` 请求体：`{"serials": [...]}`，返回 `task_ids`。
- `GET /results/{task_id}`：成功 200 返回 `task.result`；`queued/running` 返回 202 与任务状态；其余 409 `TASK_FAILED`。
- 上传上限通过模块常量 `MAX_UPLOAD_BYTES`，测试可 monkeypatch。

## 接口

```text
POST /devices/{serial}/capture  -> {serial, status, path}
POST /ocr/batch                 -> {status: "queued", task_ids}
POST /tasks                     -> {status: "queued", task_id}
GET  /tasks/{task_id}           -> task dict
GET  /results/{task_id}         -> result | 202 | 409
```

## 留给实现者

- 鉴权与远程部署放到 v1.0 之后；当前仅本机。