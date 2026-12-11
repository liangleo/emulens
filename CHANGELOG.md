# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.1] - 2026-12-11

### Added

- `EMULENS_OCR_PROVIDER` selects the OCR provider (currently `paddleocr`).
- `EMULENS_MAX_IMAGE_SIZE` configures the downscaling limit; `0` disables downscaling.
- `OCREngine` accepts explicit `provider` and `max_image_size` overrides for embedding and tests.
- Batch screenshot tasks log per-device outcome and duration (`emulens-adb --all -v`).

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

[Unreleased]: https://github.com/liangleo/emulens/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/liangleo/emulens/releases/tag/v1.0.1
[1.0.0]: https://github.com/liangleo/emulens/releases/tag/v1.0.0