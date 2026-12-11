# EmuLens Vision API

默认监听 `127.0.0.1:8000`，启动：`uv run emulens-server`。当前无鉴权，仅限本机使用。

## 端点

| Method | Endpoint | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| GET | `/devices` | 设备列表 |
| GET | `/devices/{serial}` | 设备型号、分辨率、Android 版本 |
| POST | `/devices/{serial}/capture` | 截图到 `output/` |
| POST | `/ocr` | 上传图片识别（multipart，字段 `file`） |
| POST | `/ocr/capture?serial=` | 截图并识别 |
| POST | `/ocr/batch` | 批量提交设备识别任务 |
| POST | `/tasks` | 提交单个异步任务 |
| GET | `/tasks/{task_id}` | 任务状态 |
| GET | `/results/{task_id}` | 任务结果 |
| POST | `/vision/find` | 图片关键词定位（可指定区域） |

## 任务

```json
POST /ocr/batch
{"serials": ["192.168.10.26:5561"]}
=> {"status": "queued", "task_ids": ["task-..."]}

POST /tasks
{"type": "ocr_image", "image_path": "tests/fixtures/test.png"}
{"type": "device_ocr", "serial": "192.168.10.26:5561"}
=> {"status": "queued", "task_id": "task-..."}
```

状态取值：`queued`、`running`、`success`、`failed`、`cancelled`。

- `GET /results/{id}`：成功返回标准 OCR 结果（200）；未完成返回 202 与状态；失败返回 409。
- 队列满返回 503 `TASK_QUEUE_FULL`。

## 关键词定位

```json
POST /vision/find
{
  "image_path": "tests/fixtures/test.png",
  "keyword": "BOSS",
  "mode": "contains",
  "ignore_case": false,
  "min_confidence": 0.9,
  "region": [0, 0, 1536, 120]
}
=> {"keyword": "BOSS", "matches": [{"text": "灾厄级BOSS", "confidence": 0.99, "bbox": [], "center": [1407, 46]}]}
```

`mode` 支持 `contains`（默认）、`exact`、`fuzzy`；`region` 可选，坐标为原图像素。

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

## 示例

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/devices
curl -s -F "file=@tests/fixtures/test.png" http://127.0.0.1:8000/ocr
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"serials":["192.168.10.26:5561"]}' http://127.0.0.1:8000/ocr/batch
```

完整客户端示例见 [examples/api_client.py](../examples/api_client.py)。