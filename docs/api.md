# EmuLens Vision API

默认监听 `127.0.0.1:8000`，启动：`uv run emulens-server`。当前无鉴权，仅限本机使用。

- 基础地址：`http://127.0.0.1:8000`
- JSON 请求使用 `Content-Type: application/json`；图片上传使用 `multipart/form-data`，字段名 `file`
- 设备 `serial` 直接放在路径/查询参数中，例如 `127.0.0.1:5561`、`emulator-5554`
- 错误响应统一为 [错误结构](#错误结构)

## 标准 OCR 结果

`/ocr`、`/ocr/capture`、`/results/{task_id}` 成功时返回同一结构（`items` 示例只展示一条）：

```json
{
  "schema_version": "1.0",
  "task_id": "task-12b30d230344",
  "device": null,
  "image": {
    "width": 1536,
    "height": 1024,
    "path": "/tmp/emulens-upload-xxxx.png"
  },
  "ocr": {
    "engine": "paddleocr",
    "init_duration_ms": 0.0,
    "duration_ms": 11169.59,
    "text_count": 116,
    "items": [
      {
        "text": "怪物图鉴",
        "confidence": 0.9995,
        "bbox": [[36, 12], [306, 12], [306, 83], [36, 83]],
        "center": [171, 48]
      }
    ]
  },
  "status": "success",
  "created_at": "2026-12-11T12:00:00+08:00"
}
```

说明：

- `items` 仅展示首条，实际按 `text_count` 返回全部。
- `device` 在纯图片识别时为 `null`，设备截图识别时为 `{"serial": "..."}`。
- 上传图片的 `image.path` 指向临时文件，响应返回后会被删除；设备截图路径保留在 `output/`。

## 端点

| Method | Endpoint | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/devices` | 设备列表 |
| GET | `/devices/{serial}` | 设备型号、分辨率、Android 版本 |
| POST | `/devices/{serial}/capture` | 截图到 `output/` |
| POST | `/devices/{serial}/tap` | 按坐标点击 |
| POST | `/devices/{serial}/tap_text` | 截图识别并点击匹配文本 |
| POST | `/devices/{serial}/swipe` | 两点之间滑动 |
| POST | `/devices/{serial}/type_text` | 向焦点输入文本（非 ASCII 需 ADBKeyboard） |
| POST | `/devices/{serial}/keyevent` | 发送按键事件 |
| POST | `/devices/{serial}/clear_text` | 光标移到末尾并删除 `count` 个字符 |
| POST | `/devices/{serial}/launch_app` | 按包名启动 App |
| POST | `/ocr?region=` | 上传图片识别（multipart，字段 `file`；`region=x,y,w,h` 可选） |
| POST | `/ocr/capture?serial=&region=` | 截图并识别；`region=x,y,w,h` 可选 |
| POST | `/ocr/batch` | 批量提交设备识别任务（可选 `region`） |
| POST | `/tasks` | 提交单个异步任务 |
| GET | `/tasks/{task_id}` | 任务状态 |
| GET | `/results/{task_id}` | 任务结果 |
| POST | `/vision/find` | 图片关键词定位（可指定区域） |

## GET /health

请求：

```bash
curl -s http://127.0.0.1:8000/health
```

响应 `200`：

```json
{"status": "ok", "service": "emulens"}
```

## GET /devices

请求：

```bash
curl -s http://127.0.0.1:8000/devices
```

响应 `200`：

```json
{
  "devices": [
    {
      "serial": "127.0.0.1:5561",
      "state": "device",
      "details": "product:2512BPNDAC model:2512BPNDAC device:star2qltechn transport_id:5"
    },
    {
      "serial": "emulator-5554",
      "state": "offline",
      "details": ""
    }
  ]
}
```

错误：`500 ADB_ERROR`（`adb` 不可用或命令失败）。

## GET /devices/{serial}

请求：

```bash
curl -s http://127.0.0.1:8000/devices/127.0.0.1:5561
```

响应 `200`：

```json
{
  "serial": "127.0.0.1:5561",
  "model": "2512BPNDAC",
  "android_version": "14",
  "sdk": "34",
  "resolution": "720x1280"
}
```

字段缺失时为 `null`。错误：`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/capture

请求（无请求体）：

```bash
curl -s -X POST http://127.0.0.1:8000/devices/127.0.0.1:5561/capture
```

响应 `200`：

```json
{
  "serial": "127.0.0.1:5561",
  "status": "success",
  "path": "output/127.0.0.1_5561.png"
}
```

错误：`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/tap

请求：

```json
{"x": 360, "y": 640}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"x":360,"y":640}' \
  http://127.0.0.1:8000/devices/127.0.0.1:5561/tap
```

响应 `200`：

```json
{"serial": "127.0.0.1:5561", "x": 360, "y": 640, "status": "success"}
```

坐标单位是设备屏幕像素。错误：`400 INVALID_REQUEST`（坐标为负）、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/tap_text

请求（`mode`、`region` 等字段可选）：

```json
{
  "keyword": "确定",
  "mode": "contains",
  "ignore_case": false,
  "min_confidence": 0.9,
  "region": [0, 1000, 720, 280]
}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"keyword":"确定"}' \
  http://127.0.0.1:8000/devices/127.0.0.1:5561/tap_text
```

响应 `200`：

```json
{
  "serial": "127.0.0.1:5561",
  "keyword": "确定",
  "text": "确定",
  "x": 360,
  "y": 1180,
  "status": "success"
}
```

流程：截图保存到 `output/` → OCR（可带 `region`）→ 定位第一个可点击匹配 → 点击其中心。参数含义与 `/vision/find` 相同。

错误：

- `404 TEXT_NOT_FOUND`：未找到包含坐标的匹配文本
- `400 INVALID_REQUEST`：未知匹配模式或 `region` 长度不为 4
- `404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`、`500 OCR_FAILED`

## POST /devices/{serial}/swipe

请求（`duration_ms` 可选，默认 `300`）：

```json
{"x1": 360, "y1": 1000, "x2": 360, "y2": 300, "duration_ms": 500}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"x1":360,"y1":1000,"x2":360,"y2":300}' \
  http://127.0.0.1:8000/devices/127.0.0.1:5561/swipe
```

响应 `200`：

```json
{
  "serial": "127.0.0.1:5561",
  "from": [360, 1000],
  "to": [360, 300],
  "duration_ms": 300,
  "status": "success"
}
```

坐标单位是设备屏幕像素。错误：`400 INVALID_REQUEST`（坐标为负或 `duration_ms` 为负）、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/type_text

请求：

```json
{"text": "hello"}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"text":"hello"}' \
  http://127.0.0.1:8000/devices/127.0.0.1:5561/type_text
```

响应 `200`：

```json
{"serial": "127.0.0.1:5561", "text": "hello", "input": "input", "status": "success"}
```

ASCII 走 `input text`，非 ASCII 走 ADBKeyboard（`input` 返回 `adbkeyboard`）。错误：`400 INVALID_REQUEST`（文本为空）、`400 ADBKEYBOARD_REQUIRED`（非 ASCII 未启用 ADBKeyboard）、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/keyevent

请求（`key` 可为名称或 Android keycode）：

```json
{"key": "back"}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"key":"back"}' \
  http://127.0.0.1:8000/devices/127.0.0.1:5561/keyevent
```

响应 `200`：

```json
{"serial": "127.0.0.1:5561", "key": "KEYCODE_BACK", "status": "success"}
```

支持 `back`、`home`、`enter`、`menu`、`tab`，或 `KEYCODE_*`、数字 keycode；未知值返回 `400 INVALID_REQUEST`。错误：`400 INVALID_REQUEST`、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/clear_text

请求（`count` 可选，默认 `32`）：

```json
{"count": 8}
```

先发送 `KEYCODE_MOVE_END`，再删除 `count` 次。响应 `200`：

```json
{"serial": "127.0.0.1:5561", "count": 8, "status": "success"}
```

错误：`400 INVALID_REQUEST`（count 为负数）、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /devices/{serial}/launch_app

请求：

```json
{"package": "com.android.settings"}
```

优先用 `cmd package resolve-activity` 解析 launcher activity，失败时回退 `monkey`。响应 `200`：

```json
{
  "serial": "127.0.0.1:5561",
  "package": "com.android.settings",
  "component": "com.android.settings/.Settings",
  "status": "success"
}
```

`component` 无法解析时为 `null`。错误：`400 INVALID_REQUEST`（package 为空）、`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`。

## POST /ocr

请求（multipart，字段 `file`；可选 `region=x,y,w,h` 限定识别区域）：

```bash
curl -s -F "file=@tests/fixtures/test.png" http://127.0.0.1:8000/ocr
curl -s -F "file=@tests/fixtures/test.png" "http://127.0.0.1:8000/ocr?region=0,0,720,640"
```

响应 `200`：见 [标准 OCR 结果](#标准-ocr-结果)，`device` 为 `null`。

错误：

- `400 INVALID_REQUEST`：上传文件为空
- `413 INVALID_REQUEST`：超过 20 MB 上限
- `400 INVALID_IMAGE`：图片无法读取
- `500 OCR_FAILED`：识别失败

## POST /ocr/capture

请求：

```bash
curl -s -X POST "http://127.0.0.1:8000/ocr/capture?serial=127.0.0.1:5561"
```

响应 `200`：标准 OCR 结果，示例差异如下：

```json
{
  "schema_version": "1.0",
  "task_id": "task-9b0f6c2d4e11",
  "device": {"serial": "127.0.0.1:5561"},
  "image": {
    "width": 720,
    "height": 1280,
    "path": "output/127.0.0.1_5561_capture.png"
  },
  "ocr": {
    "engine": "paddleocr",
    "init_duration_ms": 0.0,
    "duration_ms": 7189.93,
    "text_count": 47,
    "items": [
      {
        "text": "设置",
        "confidence": 0.9981,
        "bbox": [[100, 200], [180, 200], [180, 240], [100, 240]],
        "center": [140, 220]
      }
    ]
  },
  "status": "success",
  "created_at": "2026-12-11T12:00:00+08:00"
}
```

错误：`404 DEVICE_OFFLINE`、`504 ADB_TIMEOUT`、`500 ADB_ERROR`、`500 OCR_FAILED`。

## POST /ocr/batch

请求（`region` 可选，作用于每台设备）：

```json
{
  "serials": ["127.0.0.1:5561", "127.0.0.1:5563"],
  "region": [0, 0, 720, 640]
}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"serials":["127.0.0.1:5561","127.0.0.1:5563"],"region":[0,0,720,640]}' \
  http://127.0.0.1:8000/ocr/batch
```

响应 `200`：

```json
{
  "status": "queued",
  "task_ids": ["task-5f2c1a9b7d31", "task-8a1e4c6b2d90"]
}
```

错误：

- `400 INVALID_REQUEST`：`serials` 为空
- `503 TASK_QUEUE_FULL`：队列已满

## POST /tasks

请求（二选一）：

```json
{"type": "ocr_image", "image_path": "tests/fixtures/test.png"}
```

```json
{"type": "device_ocr", "serial": "127.0.0.1:5561"}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"type":"device_ocr","serial":"127.0.0.1:5561"}' \
  http://127.0.0.1:8000/tasks
```

响应 `200`：

```json
{"status": "queued", "task_id": "task-5f2c1a9b7d31"}
```

错误：`400 INVALID_REQUEST`（缺少 `image_path`/`serial` 或未知 `type`）、`503 TASK_QUEUE_FULL`。

## GET /tasks/{task_id}

请求：

```bash
curl -s http://127.0.0.1:8000/tasks/task-5f2c1a9b7d31
```

响应 `200`（运行中示例）：

```json
{
  "task_id": "task-5f2c1a9b7d31",
  "kind": "device_ocr",
  "device": {"serial": "127.0.0.1:5561"},
  "status": "running",
  "attempts": 1,
  "created_at": "2026-12-11T12:00:00+08:00",
  "started_at": "2026-12-11T12:00:01+08:00",
  "finished_at": null,
  "duration_ms": null,
  "result": null,
  "error": null
}
```

任务成功后 `result` 为标准 OCR 结果，`status` 为 `success`；失败时 `status` 为 `failed` 且 `error` 为错误信息。

错误：`404 INVALID_REQUEST`（任务不存在）。

## GET /results/{task_id}

请求：

```bash
curl -s http://127.0.0.1:8000/results/task-5f2c1a9b7d31
```

未完成时响应 `202`：

```json
{"status": "running", "task_id": "task-5f2c1a9b7d31"}
```

成功时响应 `200`：标准 OCR 结果（见 [标准 OCR 结果](#标准-ocr-结果)）。

失败时响应 `409`：

```json
{
  "schema_version": "1.0",
  "status": "error",
  "error": {"code": "TASK_FAILED", "message": "ADB 命令失败：error: device 'x' not found"}
}
```

任务不存在时响应 `404 INVALID_REQUEST`。

## POST /vision/find

请求：

```json
{
  "image_path": "tests/fixtures/test.png",
  "keyword": "BOSS",
  "mode": "contains",
  "ignore_case": false,
  "min_confidence": 0.9,
  "region": [0, 0, 1536, 120]
}
```

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"image_path":"tests/fixtures/test.png","keyword":"BOSS"}' \
  http://127.0.0.1:8000/vision/find
```

响应 `200`：

```json
{
  "keyword": "BOSS",
  "matches": [
    {
      "text": "灾厄级BOSS",
      "confidence": 0.9997,
      "bbox": [[1337, 33], [1477, 33], [1477, 60], [1337, 60]],
      "center": [1407, 46]
    }
  ]
}
```

参数：

- `mode`：`contains`（默认，子串）、`exact`（完全相等）、`fuzzy`（相似度 ≥ 0.6）
- `ignore_case`：仅影响拉丁字母比较
- `min_confidence`：过滤低置信度条目；`null` 条目保留
- `region`：可选 `[x, y, w, h]`，必须在原图范围内，坐标仍相对原图

错误：`400 INVALID_REQUEST`（未知模式或 `region` 长度不为 4）、`404 IMAGE_NOT_FOUND`、`400 INVALID_IMAGE`。

## 错误结构

```json
{
  "schema_version": "1.0",
  "status": "error",
  "error": {"code": "DEVICE_OFFLINE", "message": "..."}
}
```

| Code | HTTP | 含义 |
|---|---|---|
| `INVALID_REQUEST` | 400/404/413/422 | 参数错误、任务不存在、上传为空或超限 |
| `IMAGE_NOT_FOUND` | 404 | 图片路径不存在 |
| `INVALID_IMAGE` | 400 | 图片无法读取 |
| `OCR_FAILED` | 500 | 识别失败 |
| `DEVICE_OFFLINE` | 404 | 设备未连接或未授权 |
| `ADB_TIMEOUT` | 504 | ADB 命令超时 |
| `ADB_ERROR` | 500 | 其他 ADB 错误 |
| `TASK_QUEUE_FULL` | 503 | 任务队列已满 |
| `TASK_FAILED` | 409 | 任务执行失败 |
| `TEXT_NOT_FOUND` | 404 | 未找到可点击的文本 |
| `ADBKEYBOARD_REQUIRED` | 400 | 输入非 ASCII 文本但未启用 ADBKeyboard |

完整客户端示例见 [examples/api_client.py](../examples/api_client.py)；MCP 工具见 [mcp.md](mcp.md)。