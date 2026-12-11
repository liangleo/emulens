# Installation

## Requirements

- macOS on Apple Silicon (arm64) — the initial supported platform
- Python 3.12
- [`uv`](https://docs.astral.sh/uv/)
- Android Platform Tools (`adb`) for device features
- Network access on first OCR run (models are downloaded unless cached)
- Several GB of disk space for PaddlePaddle, PaddleOCR and models

CI runs lint and unit tests on Ubuntu as a portability check, but device and model workflows are developed and verified on macOS. Linux/Windows support is on the roadmap.

## 1. Install uv

```bash
brew install uv
# or: curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 2. Get the source

```bash
git clone git@github.com:liangleo/emulens.git
cd emulens
```

HTTPS alternative: `git clone https://github.com/liangleo/emulens.git`.

## 3. Create the environment

```bash
bash scripts/setup.sh
```

or manually:

```bash
uv python pin 3.12
uv venv
uv sync
```

`uv sync` installs the dependencies and the `emulens` package in editable mode, which registers the console scripts:

- `emulens-ocr`
- `emulens-adb`
- `emulens-server`
- `emulens-mcp`

## 4. Install Android Platform Tools

```bash
brew install --cask android-platform-tools
adb version
```

Verify devices:

```bash
adb devices
```

For TCP/IP emulators or devices:

```bash
adb connect 127.0.0.1:5555
```

Authorize the debugging prompt on the device if it appears.

## 5. Models

PaddleX caches models under `~/.paddlex/official_models/` by default. The first OCR call downloads `PP-OCRv6_medium_det` and `PP-OCRv6_medium_rec` if missing.

To use project-local models instead:

```bash
export PADDLE_OCR_DET_MODEL_DIR="$PWD/models/PP-OCRv6_medium_det"
export PADDLE_OCR_REC_MODEL_DIR="$PWD/models/PP-OCRv6_medium_rec"
```

Only set these when the directories contain complete model files.

## 6. Verify

```bash
uv run pytest
uv run emulens-ocr tests/fixtures/test.png
```

Expected: tests pass (integration test skipped by default), and the CLI prints recognized lines plus a JSON path under `output/`.

With a connected device:

```bash
uv run emulens-adb --list
uv run emulens-adb --info <serial>
uv run emulens-adb --serial <serial>
```

## 7. Optional: HTTP service and MCP

```bash
uv run emulens-server        # http://127.0.0.1:8000
uv run emulens-mcp           # stdio MCP server
```

`.mcp.json` already registers the MCP server; restart your harness after cloning so it picks up the configuration. See [docs/mcp.md](mcp.md) and [docs/api.md](api.md).

## 8. Optional: non-ASCII input (ADBKeyboard)

`type_text` sends ASCII text through `adb shell input text`. Chinese and other non-ASCII text needs [ADBKeyboard](https://github.com/senzhk/ADBKeyBoard) (MIT):

1. Download `ADBKeyboard.apk` from <https://github.com/senzhk/ADBKeyBoard/raw/master/ADBKeyboard.apk>.
2. Put it in `examples/ime/ADBKeyboard.apk` (a copy is already included in this repository).
3. Install and enable it on a device:

```bash
bash scripts/setup-adbkeyboard.sh <serial>
```

`type_text` detects enabled IMEs and uses `ADB_INPUT_TEXT` broadcasts for non-ASCII text. To restore the original keyboard:

```bash
adb -s <serial> shell ime set com.android.inputmethod.pinyin/.InputService
```

## Upgrade

```bash
git pull
uv sync
```

## Configuration

Environment variables (provider, downscaling limit, model directories) are documented in [configuration.md](configuration.md).

If something fails, see [troubleshooting.md](troubleshooting.md).