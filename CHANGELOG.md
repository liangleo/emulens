# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `repeat` accepts `while_gone_text`: a round runs only while that text is absent, so retry loops like "clear popups until the room HUD appears" can exit as soon as they succeed instead of running every round.
- Flow action `tap_any` takes one screenshot and one OCR per call, checks a list of conditions in order and taps the first match, cutting a chain of `tap.when_text` steps (one screenshot + region OCR each) to a single check.
- MCP `cancel_task` cancels a background task (`submit_flow`/`ocr_batch`): queued tasks stop immediately, running flows stop at the next step boundary (cooperative, `cancelled` status), so a runaway `repeat` flow no longer requires killing the MCP process.
- MCP `submit_flow` runs a flow in the background and returns a task id immediately, so flows longer than the client's MCP call timeout are polled via `get_task_status` instead of being aborted.
- `EMULENS_WORKERS` sets the scheduler worker count (default 1): different devices run in parallel, tasks for the same device are serialized by a per-device lock, and `OCREngine.predict` holds a lock so one shared PaddleOCR predictor is never called concurrently.

### Fixed

- `repeat` now honors `optional: true` on its nested steps: a failing optional sub-step is skipped and the loop continues instead of aborting the flow (cancellation is still propagated).

### Changed

- `clear_text` sends `KEYCODE_MOVE_END` plus all `KEYCODE_DEL` presses in one adb `input keyevent` call instead of one adb call per key, cutting a 32-character clear from ~3.8s to ~0.1s.

## [1.4.0] - 2026-12-12

### Added

- MCP `find_image` / `tap_image` locate and click icon-only UI elements with grayscale template matching (`threshold` default 0.8, templates restricted to `flows/`).
- MCP `crop_screenshot` crops a template out of an existing screenshot into `flows/<project>/templates/`, completing the capture → inspect → crop → match loop.
- Flow actions `wait_image` and `tap_image` poll screenshots with template matching, so icon-only UI no longer needs hardcoded coordinates; templates resolve relative to the flow file.

## [1.3.0] - 2026-12-12

### Added

- Flow screen cache: `screens` config matches reference screenshots with dual dHash and reuses their cached OCR results.
- `EMULENS_OCR_PROVIDER=remote` forwards OCR to a running `emulens-server` (`EMULENS_OCR_URL`, default `http://127.0.0.1:8000`), so flow/CLI/MCP processes share one PaddleOCR instead of loading a copy each.
- MCP `run_flow` resolves relative paths against `EMULENS_FLOWS_DIR` (like `list_flows`/`read_flow`/`write_flow`) instead of the process cwd.
- `EMULENS_OUTPUT_DIR` overrides the cwd-relative `output/` root for every entry point (MCP, HTTP, `emulens-ocr`, `emulens-adb`, SDK, scheduler and flow reports/screenshots), so launching MCP from another project no longer writes there.
- MCP `capture_screen` accepts an optional `path` inside `flows/` (`.png` only), so agents can save flow reference screenshots after user confirmation.
- MCP `promote_screen_reference` copies a candidate screenshot from `output/` into `flows/<project>/screens/<name>.png` (copy only; no YAML or sidecar changes).
- MCP `read_screenshot` returns the PNG itself as MCP image content (paths limited to `output/` and `flows/`), so agents can inspect the screen instead of only OCR text.
- MCP `flow_guide` returns a self-contained flow YAML reference (fields, all actions, parameters, example) so agents without repository access can author flows; the server `instructions` point to it.

## [1.2.0] - 2026-12-11

### Added

- `PADDLE_OCR_DET_MODEL_NAME` / `PADDLE_OCR_REC_MODEL_NAME` select OCR model variants; `PP-OCRv6_small_*` measured ~3× faster on full-screen OCR (13.6s vs 40.4s for 6 devices) with a small accuracy cost. Medium remains the default.

## [1.1.0] - 2026-12-11

### Added

- MCP server sends onboarding `instructions` on connect; `docs/mcp.md` documents prerequisites and a first-use verification chain.
- `swipe`, `type_text` and `keyevent` are exposed over HTTP (`/devices/{serial}/swipe`, `/type_text`, `/keyevent`), MCP (`swipe`, `type_text`, `keyevent`) and the SDK (`EmuLens.swipe`, `type_text`, `keyevent`).
- `region` is supported everywhere OCR runs: MCP `ocr_image`, `ocr_device`, `ocr_batch`, `find_text`, `find_text_coordinates`, `tap_text`; HTTP `/ocr`, `/ocr/capture`, `/ocr/batch`; SDK `ocr_image`, `ocr_device`, `find_text`, `find_text_coordinates`, `submit_batch`; and `emulens-ocr --region`.
- Real-device input integration tests gated by `EMULENS_RUN_ADB=1` (optional `EMULENS_ADB_SERIAL`), covering `keyevent`, `launch_app`, `swipe`, `type_text` (ASCII and non-ASCII) and `clear_text`.
- `clear_text` and `launch_app` are exposed over HTTP (`/devices/{serial}/clear_text`, `/launch_app`), MCP (`clear_text`, `launch_app`) and the SDK (`EmuLens.clear_text`, `launch_app`).

### Changed

- FastAPI metadata reads the version from the installed package instead of a hardcoded string.

### Fixed

- Non-ASCII input without ADBKeyboard returns `400 ADBKEYBOARD_REQUIRED` instead of `500 ADB_ERROR`.
- `/ocr/capture` sanitizes the serial before building the output filename.
- `swipe` rejects negative coordinates and `keyevent` rejects unknown key names.

## [1.0.1] - 2026-12-11

### Added

- `EMULENS_OCR_PROVIDER` selects the OCR provider (currently `paddleocr`).
- `EMULENS_MAX_IMAGE_SIZE` configures the downscaling limit; `0` disables downscaling.
- `OCREngine` accepts explicit `provider` and `max_image_size` overrides for embedding and tests.
- Batch screenshot tasks log per-device outcome and duration (`emulens-adb --all -v`).
- Tap actions: `emulens.adb_input.tap(serial, x, y)` and `tap_text` (capture → OCR → locate → tap), exposed over HTTP (`/devices/{serial}/tap`, `/devices/{serial}/tap_text`), MCP (`tap`, `tap_text`) and the SDK (`EmuLens.tap`, `tap_text`).
- Input actions `swipe`, `type_text` (ASCII) and `keyevent` in `emulens.adb_input`.
- Declarative YAML flows: `emulens-flow` CLI and `EmuLens.run_flow` execute `wait_text`, `wait_gone`, `assert_text`, `tap_text`, `tap`, `swipe`, `type_text`, `keyevent`, `screenshot`, `sleep`, `launch_app`, `clear_text`, `flow` and `repeat` steps with variable substitution, per-step reports and failure screenshots (`output/flows/`).
- MCP flow library tools `list_flows`, `read_flow`, `write_flow` (validated, restricted to `flows/`) and `run_flow`.
- Flow composition: a `flow` step runs a sub-flow (paths relative to the parent file, inherited variables, cycle detection).
- Flow `resolution` (default `720x1280`): `tap`/`swipe` coordinates scale to the device's actual screen size; `tap_text` uses device pixels already.
- Optional top-level steps (`optional: true`): a failing step (including undefined variables) is recorded as `skipped` and the flow continues.
- Non-ASCII `type_text` support through ADBKeyboard `ADB_INPUT_TEXT` broadcasts, with `scripts/setup-adbkeyboard.sh` to install and enable the IME; the APK and install notes live in `examples/ime/`.
- Flow templates in `examples/flows/` (`demo.yaml`, `example-suite.yaml`); setup copies them to `flows/example/`. The `flows/` library itself is local user data and is gitignored.

## [1.0.0] - 2026-12-11

### Added

- Local image OCR with PaddleOCR 3.8 and a lazy-loaded, pluggable provider layer.
- Standardized OCR result schema with `schema_version`, task/device/image metadata, confidence, bounding boxes and centers.
- Downscaling for images over 1920 px with coordinates mapped back to the original image.
- ADB device listing, device info (model, resolution, Android version), single and batch screenshots with per-device failure isolation.
- Bounded task scheduler with statuses, retries, statistics and batch device OCR.
- FastAPI service: device capture, upload OCR, batch OCR, asynchronous tasks and results, unified error responses and a 20 MB upload limit.
- Keyword locating (`contains`, `exact`, `fuzzy`), center extraction, reading-order sorting and region OCR.
- MCP stdio server with `list_devices`, `get_device_info`, `capture_screen`, `ocr_image`, `ocr_device`, `ocr_batch`, `find_text`, `find_text_coordinates` and `get_task_status`.
- Python SDK (`EmuLens`) and examples for image OCR, single-device and multi-device flows.
- CLI entry points: `emulens-ocr`, `emulens-adb`, `emulens-server`, `emulens-mcp`.
- Documentation: architecture, API, MCP, configuration, roadmap, design and plan notes.
- CI workflow running lint and unit tests on Ubuntu.
- Release workflow (`.github/workflows/release.yml`) building and publishing a GitHub Release on `v*` tags.

### Changed

- Project and package renamed to `emulens` with a src-layout, console scripts and hatchling packaging.
- OCR results replaced the old `score`/`box`/`elapsed_seconds` fields with `confidence`/`bbox`/`*_ms`.

### Fixed

- MCP list results are wrapped in objects (`{devices: [...]}`, `{coordinates: [...]}`) so clients receive valid JSON text.
- Import-time name shadowing in the MCP server that broke `list_devices`.

[Unreleased]: https://github.com/liangleo/emulens/compare/v1.4.0...HEAD
[1.4.0]: https://github.com/liangleo/emulens/releases/tag/v1.4.0
[1.3.0]: https://github.com/liangleo/emulens/releases/tag/v1.3.0
[1.2.0]: https://github.com/liangleo/emulens/releases/tag/v1.2.0
[1.1.0]: https://github.com/liangleo/emulens/releases/tag/v1.1.0
[1.0.1]: https://github.com/liangleo/emulens/releases/tag/v1.0.1
[1.0.0]: https://github.com/liangleo/emulens/releases/tag/v1.0.0