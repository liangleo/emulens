# EmuLens

[English](README.md) | **简体中文**

面向 Android 模拟器的本地 OCR 与视觉工具包：PaddleOCR 3.8.0 + PaddlePaddle 3.2.0，
支持本地图片识别、ADB 截图、FastAPI 服务与 MCP 接入。初始平台 macOS Apple Silicon / Python 3.12。

架构设计见 [docs/architecture.md](docs/architecture.md)，功能规划见 [ROADMAP.md](ROADMAP.md)。安装见 [docs/installation.md](docs/installation.md)，常见问题见 [docs/troubleshooting.md](docs/troubleshooting.md)。

## 1. 环境要求

- macOS Apple Silicon（arm64）
- Python 3.12
- `uv`
- Android Platform Tools（提供 `adb`）
- 首次运行需要下载 OCR 模型；可提前放入 `models/`，也可让 PaddleX 使用默认缓存目录。

## 2. 初始化

```bash
cd emulens
uv python pin 3.12
uv venv
uv sync
```

如果你已经在当前目录创建了 `.venv` 并安装过依赖，可直接执行：

```bash
uv sync
```

也可以直接运行 `bash scripts/setup.sh` 一键完成。

## 3. 模型选择与目录

默认模型是 `PP-OCRv6_medium_det` / `PP-OCRv6_medium_rec`。需要速度时可选 small 档位（实测 720×1280 游戏界面约 2.7× 提速；`tiny` 更快但样例中漏掉关键文本）：

```bash
export PADDLE_OCR_DET_MODEL_NAME=PP-OCRv6_small_det
export PADDLE_OCR_REC_MODEL_NAME=PP-OCRv6_small_rec
```

默认模型缓存位置仍由 PaddleX 管理（通常在 `~/.paddlex/official_models/`）。
本项目的 `models/` 用于项目级模型资产。可通过环境变量指定模型目录：

```bash
export PADDLE_OCR_DET_MODEL_DIR="$PWD/models/PP-OCRv6_medium_det"
export PADDLE_OCR_REC_MODEL_DIR="$PWD/models/PP-OCRv6_medium_rec"
```

只有在对应目录中已放置完整模型文件时才设置这两个变量。未设置时使用 PaddleOCR 默认模型下载/缓存机制。

## 4. 本地图片识别

```bash
uv run emulens-ocr tests/fixtures/test.png
uv run emulens-ocr tests/fixtures/test.png --region 0,0,720,640
```

传入其他图片的路径即可。结果 JSON 保存在 `output/`。

## 5. 关键词定位

```python
from emulens.ocr import get_ocr_engine
from emulens.vision import find_text, find_text_center

result = get_ocr_engine().predict("tests/fixtures/test.png")
print(find_text_center(result["ocr"]["items"], "怪物图鉴"))   # [172, 48]
print(find_text(result["ocr"]["items"], "BOSS", mode="fuzzy"))
```

也支持区域识别：`predict(..., region=(x, y, w, h))`，坐标仍相对原图。HTTP 接口见 [docs/api.md](docs/api.md) 的 `/vision/find`。

## 6. ADB 截图

```bash
uv run emulens-adb --list
uv run emulens-adb --info 127.0.0.1:5561
uv run emulens-adb --serial emulator-5554 --output output/screenshot.png
uv run emulens-adb --all          # 截图所有在线设备到 output/captures/
```

也可以直接调用 `adb`：

```bash
adb devices
adb -s emulator-5554 exec-out screencap -p > output/screenshot.png
```

## 7. HTTP 服务

```bash
uv run emulens-server
```

接口：
- `GET /health`：服务状态
- `GET /devices`：ADB 设备列表
- `GET /devices/{serial}`：设备型号、分辨率与 Android 版本
- `POST /devices/{serial}/capture`：设备截图
- `POST /devices/{serial}/tap`：按坐标点击
- `POST /devices/{serial}/tap_text`：截图识别并点击匹配文本
- `POST /devices/{serial}/swipe`：在两点之间滑动
- `POST /devices/{serial}/type_text`：向焦点输入文本；非 ASCII 需 ADBKeyboard
- `POST /devices/{serial}/keyevent`：发送按键（`back`/`home`/`enter`/`menu`/`tab` 或 keycode）
- `POST /devices/{serial}/clear_text`：光标移到末尾并删除 `count` 个字符
- `POST /devices/{serial}/launch_app`：按包名启动 App
- `POST /ocr`：上传图片进行 OCR（multipart 字段名 `file`；可选 `region=x,y,w,h`）
- `POST /ocr/capture`：指定 `serial`，先截图再识别；可选 `region=x,y,w,h`
- `POST /ocr/batch`：批量提交设备识别任务（可选 `region: [x, y, w, h]`）
- `POST /tasks`、`GET /tasks/{task_id}`、`GET /results/{task_id}`：异步任务

错误结构与错误码见 [docs/api.md](docs/api.md)。

示例：

```bash
curl -F "file=@tests/fixtures/test.png" http://127.0.0.1:8000/ocr
curl -X POST "http://127.0.0.1:8000/ocr/capture?serial=emulator-5554"
```

## 8. MCP 服务器

通过 stdio 暴露 `list_devices`、`get_device_info`、`capture_screen`、`ocr_image`、`ocr_device`、`ocr_batch`、`find_text`、`find_text_coordinates`、`tap`、`tap_text`、`swipe`、`type_text`、`keyevent`、`clear_text`、`launch_app`、`run_flow`、`list_flows`、`read_flow`、`write_flow`、`flow_guide`、`promote_screen_reference`、`read_screenshot`、`find_image`、`tap_image`、`crop_screenshot`、`submit_flow`、`cancel_task`、`get_task_status` 共 28 个工具，详见 [docs/mcp.md](docs/mcp.md)：

```bash
uv run emulens-mcp
```

项目根目录的 `.mcp.json` 已注册该服务，Claude Code 等 harness 打开本项目后即可直接调用。

### 声明式流程

测试套件用 YAML 描述设备流程，通过 `emulens-flow` 或 MCP `run_flow` 执行：

```bash
uv run emulens-flow flows/example/example-suite.yaml --serial 192.168.10.26:5561 \
  --var name=demo
```

动作：`wait_text`、`wait_gone`、`assert_text`、`tap_text`、`tap`、`swipe`、`type_text`、`keyevent`、`screenshot`、`sleep`、`launch_app`、`clear_text`、`flow`、`repeat`。用 `flow` 组合测试套件（参考 `examples/flows/example-suite.yaml`）。报告与失败截图写入 `output/flows/`；坐标按 `resolution` 基准（默认 `720x1280`）编写，运行时自动缩放；模板在 `examples/flows/`（安装时复制到 `flows/example/`），自己的流程放在 `flows/`（本地运行库、不提交 Git；MCP `list_flows` / `read_flow` / `write_flow` 管理）。详见 [docs/flows.md](docs/flows.md)。

## 9. 批量任务与基准

多设备截图+识别通过有界队列调度（默认单 worker，`EMULENS_WORKERS` 可调）。不同设备任务并行，同一设备由设备锁串行，OCR 推理本身仍串行：

```python
from emulens.scheduler import TaskScheduler
from emulens.scheduler.operations import submit_batch

scheduler = TaskScheduler()
task_ids = submit_batch(scheduler, ["127.0.0.1:5561"])
task = scheduler.wait(task_ids[0])
print(task["status"], task["result"]["ocr"]["text_count"])
scheduler.shutdown()
```

性能基准：`uv run python scripts/benchmark.py`，报告写入 `output/benchmark.json`。

### Python SDK

```python
from emulens.sdk import EmuLens

client = EmuLens()
print(client.devices())                                   # 在线设备
print(client.ocr_image("tests/fixtures/test.png")["ocr"]["text_count"])
print(client.find_text_coordinates("tests/fixtures/test.png", "怪物图鉴"))
```

`ocr_image`、`find_text`、`find_text_coordinates` 支持 `region=[x, y, w, h]`，只识别指定区域。`EmuLens.run_flow` 的路径按当前工作目录解析（与 `emulens-flow` CLI 一致）；MCP `run_flow` 则以 `EMULENS_FLOWS_DIR` 为基准。

更多示例见 `examples/`。

## 10. 测试

```bash
uv run pytest                            # 单元测试（mock 模型与 adb，秒级）
EMULENS_RUN_OCR=1 uv run pytest          # 含真实模型 OCR 冒烟测试
EMULENS_RUN_OCR=1 uv run pytest -m integration  # 只跑真实模型测试
EMULENS_RUN_ADB=1 uv run pytest -m integration  # 只跑真机输入动作测试（需在线设备）
```

样例图位于 `tests/fixtures/test.png`。

## 11. 说明

- OCR 引擎采用懒加载，服务启动时不会立即加载模型。
- 首次调用 OCR 可能较慢，因为需要初始化模型。
- ADB 命令通过 `subprocess` 调用；请确保 `adb` 已在 `PATH` 中。
- 当前是单进程、CPU 推理的基础版本。多模拟器并行时建议先测量单实例吞吐量，再决定是否启用多进程/队列。
- 配置（Provider、降采样阈值、模型目录）见 [docs/configuration.md](docs/configuration.md)。