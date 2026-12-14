# EmuLens 配置

## 环境

- Python 3.12、uv；`uv sync` 安装依赖与 editable 包。
- `adb` 需在 `PATH` 中。
- 首次 OCR 会下载/加载模型（约 1.2s 缓存加载，冷下载更久）。

## 模型选择与目录

| 环境变量 | 说明 |
|---|---|
| `PADDLE_OCR_DET_MODEL_NAME` | 检测模型名，如 `PP-OCRv6_small_det` |
| `PADDLE_OCR_REC_MODEL_NAME` | 识别模型名，如 `PP-OCRv6_small_rec` |
| `PADDLE_OCR_DET_MODEL_DIR` | 自定义检测模型目录（完整时才传入） |
| `PADDLE_OCR_REC_MODEL_DIR` | 自定义识别模型目录 |

默认加载 `PP-OCRv6_medium_det` / `PP-OCRv6_medium_rec`。需要速度时可选轻量档位（实测 720×1280 游戏界面约 2.7× 提速，代价是少量文字误读）：

```bash
export PADDLE_OCR_DET_MODEL_NAME=PP-OCRv6_small_det
export PADDLE_OCR_REC_MODEL_NAME=PP-OCRv6_small_rec
```

`PP-OCRv6_tiny_*` 更快，但实测会漏掉部分关键文本；`PP-OCRv5_mobile_*` 比 v6_small 慢且精度更低，不推荐。未设置模型名/目录时使用 PaddleX 默认缓存 `~/.paddlex/official_models/`。项目 `models/` 仅存放可选本地模型，已被 gitignore（保留 `.gitkeep`）。

## 输出目录

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `EMULENS_OUTPUT_DIR` | `output` | 所有生成物的根目录：MCP 截图、`emulens-ocr` JSON、`emulens-adb` 截图、SDK、HTTP 截图、批量任务与流程报告（`<根>/flows/`）；相对值按启动进程的 cwd 解析 |

从业务工程启动 MCP 时建议设成绝对路径，避免截图和报告落进业务仓库：

```bash
export EMULENS_OUTPUT_DIR=/path/to/emulens/output
```

显式传入的 `--output` / `output_dir` 参数优先于该环境变量。

## 共享模型（remote provider）

`emulens-flow`、`emulens-ocr`、`emulens-mcp` 都是独立进程，默认各自加载一份 PaddleOCR（实测初始化约 1.4s、常驻约 860MB）。需要同时或反复运行时，先启动 `uv run emulens-server`，再让客户端走 HTTP：

```bash
export EMULENS_OCR_PROVIDER=remote
export EMULENS_OCR_URL=http://127.0.0.1:8000   # 默认值
uv run emulens-flow flows/example/example-suite.yaml --serial emulator-5554
```

服务端处理截图并返回标准 OCR 结果，客户端不再加载模型。两点注意：

- 只给客户端进程设置；不要给 `emulens-server` 自己设置 `EMULENS_OCR_PROVIDER=remote`，否则会请求自身。
- 每帧截图多一次 localhost HTTP 往返（毫秒级），单次运行不值得，反复起进程时收益明显。

## OCR 行为

| 环境变量 | 默认 | 说明 |
|---|---|---|
| `EMULENS_OCR_PROVIDER` | `paddleocr` | OCR Provider：`paddleocr`（本地模型）或 `remote`（转发到运行中的 `emulens-server`），未知值报错 |
| `EMULENS_OCR_URL` | `http://127.0.0.1:8000` | `remote` Provider 调用的服务地址 |
| `EMULENS_MAX_IMAGE_SIZE` | `1920` | 降采样上限（宽/高较长边）；`0` 关闭降采样 |
| `EMULENS_WORKERS` | `1` | 调度器 worker 数；`>1` 时不同设备任务并行，同一设备由设备锁串行，OCR 推理仍串行 |

## 输出

| 路径 | 内容 |
|---|---|
| `output/` | OCR JSON、单张截图、可视化图 |
| `output/captures/` | 批量截图（`{safe_serial}.png`） |
| `output/benchmark.json` | 基准测试报告 |

## 运行参数

- API 上传上限：`MAX_UPLOAD_BYTES = 20MB`。
- ADB 默认超时：列表/信息 20s，截图 30s。
- 调度器默认：单 worker（`EMULENS_WORKERS` 可调）、队列上限 100；同一设备由设备锁串行，队列满时拒绝提交。
- 区域 OCR 降采样阈值：与 `EMULENS_MAX_IMAGE_SIZE` 一致（默认 1920px，仅缩小不放大）。
- 服务默认监听 `127.0.0.1:8000`，仅本机。

## 测试开关

| 变量 | 作用 |
|---|---|
| `EMULENS_RUN_OCR=1` | 运行真实模型 OCR 集成测试 |