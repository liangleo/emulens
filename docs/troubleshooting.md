# Troubleshooting

## `adb: command not found` / `RuntimeError: 找不到 adb`

Install Android Platform Tools and make sure `adb` is on `PATH`:

```bash
brew install --cask android-platform-tools
which adb
```

`emulens-adb` and device-related API/MCP tools will fail until `adb` is available.

## Device not listed, offline, or unauthorized

```bash
adb devices -l
adb kill-server
adb start-server
adb devices
```

- `unauthorized`: accept the USB debugging prompt on the device.
- `offline`: restart the emulator or reconnect.
- TCP/IP device: `adb connect <ip>:<port>` and confirm the port.
- `device 'x' not found`: the serial is wrong or the device is no longer connected.

In EmuLens, a missing device produces `RuntimeError: 设备未连接或未授权：<serial>` or the API/MCP equivalent (`DEVICE_OFFLINE`).

## `ModuleNotFoundError: No module named 'emulens'`

Run commands through uv from the repository root:

```bash
uv sync
uv run python -c "import emulens; print(emulens.__file__)"
```

Do not run `python` from the system environment; the package is installed into the project `.venv`.

## PaddleOCR model download fails

Symptoms: long first run, timeout, or an SSL/network error while loading models.

- Check network access and any proxy settings.
- Retry; PaddleX resumes partially downloaded files.
- Or download the models manually and point `PADDLE_OCR_DET_MODEL_DIR` / `PADDLE_OCR_REC_MODEL_DIR` at complete directories.
- Cached models live under `~/.paddlex/official_models/`; deleting an incomplete directory forces a clean re-download.

## First OCR call is slow

Normal. Models are lazy-loaded: cached initialization takes about 1.2s, and CPU inference is roughly 6–11s per screenshot depending on resolution. Reuse the same process (server, MCP server or scheduler) to avoid paying initialization per call.

## High memory use / multiple PaddleOCR instances

The scheduler defaults to one worker so only one model instance is loaded. Do not start multiple `emulens-server` or MCP processes on the same machine without measuring memory. Raise worker counts only after benchmarking.

## `任务队列已满` / `TASK_QUEUE_FULL`

The bounded queue (default 100) is full. Wait for tasks to finish, submit fewer devices, or raise the limit when constructing `TaskScheduler` in code.

## HTTP errors

| Symptom | Meaning |
|---|---|
| 404 `IMAGE_NOT_FOUND` | The image path does not exist |
| 400 `INVALID_IMAGE` | OpenCV could not read the image |
| 404 `DEVICE_OFFLINE` | Device not connected/authorized |
| 413 `INVALID_REQUEST` | Upload exceeds 20 MB |
| 409 `TASK_FAILED` | Task finished as `failed`; read `error` |
| 503 `TASK_QUEUE_FULL` | Queue full |
| 504 `ADB_TIMEOUT` | ADB command timed out |

Full response structure: [api.md](api.md).

## MCP tools are missing

- Restart the harness/editor after changing `.mcp.json`; MCP configuration is read at startup.
- Run `uv run emulens-mcp` manually to check the server starts without errors.
- The server name is `emulens`; tools are exposed as `mcp__emulens__*`.
- Ensure the harness launches the server from the repository root (the command relies on the project environment).

## Tests

- Most tests mock the model and `adb`, so they are fast and require no device.
- The real-model test is skipped unless `EMULENS_RUN_OCR=1` is set:

```bash
EMULENS_RUN_OCR=1 uv run pytest -m integration
```

## CI

CI runs `uv sync --frozen`, `uv run ruff check .` and `uv run pytest`. If it fails after a dependency change, run `uv lock` locally and commit the updated `uv.lock`.

## Coordinates look wrong

Coordinates are always relative to the original image. If you resized or cropped outside EmuLens, map them yourself. Region OCR (`region=(x, y, w, h)`) requires a positive region fully inside the image; otherwise `ValueError` is raised.