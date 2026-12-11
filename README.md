# EmuLens

面向 Android 模拟器的本地 OCR 与视觉工具包：PaddleOCR 3.8.0 + PaddlePaddle 3.2.0，
支持本地图片识别、ADB 截图、FastAPI 服务与 MCP 接入。初始平台 macOS Apple Silicon / Python 3.12。

架构设计见 [docs/architecture.md](docs/architecture.md)，功能规划见 [ROADMAP.md](ROADMAP.md)。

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

## 3. 模型目录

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
```

传入其他图片的路径即可。结果 JSON 保存在 `output/`。

## 5. ADB 截图

```bash
uv run emulens-adb --list
uv run emulens-adb --info 192.168.10.26:5561
uv run emulens-adb --serial emulator-5554 --output output/screenshot.png
uv run emulens-adb --all          # 截图所有在线设备到 output/captures/
```

也可以直接调用 `adb`：

```bash
adb devices
adb -s emulator-5554 exec-out screencap -p > output/screenshot.png
```

## 6. HTTP 服务

```bash
uv run emulens-server
```

接口：
- `GET /health`：服务状态
- `GET /devices`：ADB 设备列表
- `GET /devices/{serial}`：设备型号、分辨率与 Android 版本
- `POST /ocr`：上传图片进行 OCR（multipart 字段名 `file`）
- `POST /ocr/capture`：指定 `serial`，先截图再识别

示例：

```bash
curl -F "file=@tests/fixtures/test.png" http://127.0.0.1:8000/ocr
curl -X POST "http://127.0.0.1:8000/ocr/capture?serial=emulator-5554"
```

## 7. MCP 服务器

通过 stdio 暴露 `ocr_image`、`adb_list_devices`、`get_device_info`、`ocr_capture` 四个工具：

```bash
uv run emulens-mcp
```

项目根目录的 `.mcp.json` 已注册该服务，Claude Code 等 harness 打开本项目后即可直接调用。

## 8. 测试

```bash
uv run pytest                            # 单元测试（mock 模型与 adb，秒级）
EMULENS_RUN_OCR=1 uv run pytest          # 含真实模型 OCR 冒烟测试
EMULENS_RUN_OCR=1 uv run pytest -m integration  # 只跑真实模型测试
```

样例图位于 `tests/fixtures/test.png`。

## 9. 说明

- OCR 引擎采用懒加载，服务启动时不会立即加载模型。
- 首次调用 OCR 可能较慢，因为需要初始化模型。
- ADB 命令通过 `subprocess` 调用；请确保 `adb` 已在 `PATH` 中。
- 当前是单进程、CPU 推理的基础版本。多模拟器并行时建议先测量单实例吞吐量，再决定是否启用多进程/队列。
