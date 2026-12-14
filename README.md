# EmuLens

**English** | [简体中文](README.zh-CN.md)

A local OCR and computer-vision toolkit for Android emulators, powered by PaddleOCR 3.8.0 and PaddlePaddle 3.2.0. It provides image OCR, ADB capture, a FastAPI service and an MCP server. Initial platform: macOS Apple Silicon / Python 3.12.

See [docs/architecture.md](docs/architecture.md) for the architecture and [ROADMAP.md](ROADMAP.md) for the roadmap. Install: [docs/installation.md](docs/installation.md). Problems: [docs/troubleshooting.md](docs/troubleshooting.md).

## 1. Requirements

- macOS Apple Silicon (arm64)
- Python 3.12
- [`uv`](https://docs.astral.sh/uv/)
- Android Platform Tools (`adb`)
- OCR models are loaded on first use; they can also be placed under `models/` or left to PaddleX's default cache.

## 2. Setup

```bash
cd emulens
uv python pin 3.12
uv venv
uv sync
```

If `.venv` already exists, `uv sync` is enough. You can also run `bash scripts/setup.sh`.

## 3. Model selection and directories

The default models are `PP-OCRv6_medium_det` / `PP-OCRv6_medium_rec`. To trade some accuracy for speed, select the small variants (measured ~2.7× faster on a 720×1280 game screen; `tiny` is faster still but missed key texts in our sample):

```bash
export PADDLE_OCR_DET_MODEL_NAME=PP-OCRv6_small_det
export PADDLE_OCR_REC_MODEL_NAME=PP-OCRv6_small_rec
```

Model caching is managed by PaddleX (usually `~/.paddlex/official_models/`). The project-level `models/` directory is optional. Point to local model directories with:

```bash
export PADDLE_OCR_DET_MODEL_DIR="$PWD/models/PP-OCRv6_medium_det"
export PADDLE_OCR_REC_MODEL_DIR="$PWD/models/PP-OCRv6_medium_rec"
```

Only set these when the directories contain complete model files; otherwise PaddleOCR downloads/caches models itself.

## 4. Local image OCR

```bash
uv run emulens-ocr tests/fixtures/test.png
uv run emulens-ocr tests/fixtures/test.png --region 0,0,720,640
```

Pass any image path. The JSON result is written to `output/`.

## 5. Keyword locating

```python
from emulens.ocr import get_ocr_engine
from emulens.vision import find_text, find_text_center

result = get_ocr_engine().predict("tests/fixtures/test.png")
print(find_text_center(result["ocr"]["items"], "怪物图鉴"))   # [172, 48]
print(find_text(result["ocr"]["items"], "BOSS", mode="fuzzy"))
```

Region OCR is supported with `predict(..., region=(x, y, w, h))`; coordinates remain relative to the original image. The HTTP endpoint is `/vision/find` (see [docs/api.md](docs/api.md)).

## 6. ADB capture

```bash
uv run emulens-adb --list
uv run emulens-adb --info 127.0.0.1:5561
uv run emulens-adb --serial emulator-5554 --output output/screenshot.png
uv run emulens-adb --all          # capture every online device into output/captures/
```

You can also call `adb` directly:

```bash
adb devices
adb -s emulator-5554 exec-out screencap -p > output/screenshot.png
```

## 7. HTTP service

```bash
uv run emulens-server
```

Endpoints:

- `GET /health` — service status
- `GET /devices` — ADB device list
- `GET /devices/{serial}` — model, resolution and Android version
- `POST /devices/{serial}/capture` — capture a device
- `POST /devices/{serial}/tap` — tap screen coordinates
- `POST /devices/{serial}/tap_text` — capture, locate text and tap it
- `POST /devices/{serial}/swipe` — swipe between two coordinates
- `POST /devices/{serial}/type_text` — type text into the focused field; non-ASCII needs ADBKeyboard
- `POST /devices/{serial}/keyevent` — send a key event (`back`/`home`/`enter`/`menu`/`tab` or a keycode)
- `POST /devices/{serial}/clear_text` — move the cursor to the end and delete `count` characters
- `POST /devices/{serial}/launch_app` — launch an app by package name
- `POST /ocr?region=` — upload an image for OCR (multipart field `file`; optional `region=x,y,w,h`)
- `POST /ocr/capture?serial=&region=` — capture then OCR (optional `region=x,y,w,h`)
- `POST /ocr/batch` — submit batch device OCR tasks (optional `region: [x, y, w, h]`)
- `POST /tasks`, `GET /tasks/{task_id}`, `GET /results/{task_id}` — asynchronous tasks

Error structure and codes: [docs/api.md](docs/api.md).

```bash
curl -F "file=@tests/fixtures/test.png" http://127.0.0.1:8000/ocr
curl -X POST "http://127.0.0.1:8000/ocr/capture?serial=emulator-5554"
```

## 8. MCP server

Exposes twenty-eight stdio tools: `list_devices`, `get_device_info`, `capture_screen`, `ocr_image`, `ocr_device`, `ocr_batch`, `find_text`, `find_text_coordinates`, `tap`, `tap_text`, `swipe`, `type_text`, `keyevent`, `clear_text`, `launch_app`, `run_flow`, `submit_flow`, `cancel_task`, `list_flows`, `read_flow`, `write_flow`, `flow_guide`, `promote_screen_reference`, `read_screenshot`, `find_image`, `tap_image`, `crop_screenshot`, `get_task_status`. See [docs/mcp.md](docs/mcp.md).

```bash
uv run emulens-mcp
```

The repository's `.mcp.json` registers the server, so harnesses such as Claude Code can use it as soon as the project is opened.

### Declarative flows

Test suites can describe device flows in YAML and run them through `emulens-flow` or the `run_flow` MCP tool:

```bash
uv run emulens-flow flows/example/example-suite.yaml --serial 192.168.10.26:5561 \
  --var name=demo
```

Steps: `wait_text`, `wait_gone`, `assert_text`, `tap_text`, `tap`, `swipe`, `type_text`, `keyevent`, `screenshot`, `sleep`, `launch_app`, `clear_text`, `flow`, `repeat`, `wait_image`, `tap_image`. Compose suites with `flow` (see `examples/flows/example-suite.yaml`). Reports and failure screenshots go to `output/flows/`. Coordinates use a `resolution` base (default `720x1280`) and scale to the device automatically. Templates live in `examples/flows/` (setup copies them to `flows/example/`); your own flows live in `flows/` (local, gitignored; MCP `list_flows` / `read_flow` / `write_flow`). See [docs/flows.md](docs/flows.md).

## 9. Batch tasks and benchmark

Multi-device capture + OCR runs through a bounded scheduler with a single worker by default. Set `EMULENS_WORKERS` to run different devices in parallel; tasks for the same device are serialized by a per-device lock, and OCR inference itself stays serial behind the engine lock:

```python
from emulens.scheduler import TaskScheduler
from emulens.scheduler.operations import submit_batch

scheduler = TaskScheduler()
task_ids = submit_batch(scheduler, ["127.0.0.1:5561"])
task = scheduler.wait(task_ids[0])
print(task["status"], task["result"]["ocr"]["text_count"])
scheduler.shutdown()
```

Benchmark: `uv run python scripts/benchmark.py` (report written to `output/benchmark.json`).

### Python SDK

```python
from emulens.sdk import EmuLens

client = EmuLens()
print(client.devices())                                   # online devices
print(client.ocr_image("tests/fixtures/test.png")["ocr"]["text_count"])
print(client.find_text_coordinates("tests/fixtures/test.png", "怪物图鉴"))
```

`ocr_image`, `find_text` and `find_text_coordinates` accept `region=[x, y, w, h]` to limit OCR to part of the image. Flow paths in `EmuLens.run_flow` resolve against the current working directory, like the `emulens-flow` CLI; MCP `run_flow` resolves against `EMULENS_FLOWS_DIR` instead.

More examples in `examples/`.

## 10. Tests

```bash
uv run pytest                            # unit tests (mocked model and adb, sub-second)
EMULENS_RUN_OCR=1 uv run pytest          # include the real-model OCR smoke test
EMULENS_RUN_OCR=1 uv run pytest -m integration  # real-model tests only
EMULENS_RUN_ADB=1 uv run pytest -m integration  # real-device input tests (online device required)
```

The sample image lives at `tests/fixtures/test.png`.

## 11. Notes

- OCR models are lazy-loaded; the server does not load them at startup.
- The first OCR call can be slow while models initialize.
- ADB commands are executed via `subprocess`; make sure `adb` is on `PATH`.
- The current baseline is a single-process, CPU-inference tool. Measure single-instance throughput before enabling multiple processes or workers.
- Configuration (provider, downscaling limit, model directories): [docs/configuration.md](docs/configuration.md).