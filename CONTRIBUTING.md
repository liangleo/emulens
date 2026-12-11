# Contributing to EmuLens

Thanks for your interest. EmuLens is a local OCR and Android-emulator vision toolkit; contributions that keep it small and testable are welcome.

## Development setup

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), and `adb` on `PATH` for device features.

```bash
git clone git@github.com:liangleo/emulens.git
cd emulens
uv sync
uv run pytest
```

## Workflow

1. Open an issue describing the problem or feature.
2. For new features or behavior changes, add a design note under `docs/superpowers/specs/` and a plan under `docs/superpowers/plans/`.
3. Write the failing test first, then the minimal implementation (TDD). Do not add implementation without a failing test.
4. Keep the public OCR result schema unchanged unless the change is explicitly about it: `schema_version`, `task_id`, `device`, `image`, `ocr{engine, init_duration_ms, duration_ms, text_count, items[{text, confidence, bbox, center}]}`, `status`, `created_at`.
5. Update docs (`README.md`, `README.zh-CN.md`, `docs/`) when behavior changes.

## Checks

```bash
uv run ruff check .
uv run pytest
# Real PaddleOCR model smoke test (needs models cached or downloadable):
EMULENS_RUN_OCR=1 uv run pytest -m integration
```

CI runs lint and unit tests on Ubuntu for every push and pull request.

## Commit style

Use [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`. Keep each commit focused.

## Pull requests

- Describe the problem and the chosen approach.
- Link the related issue.
- Include test output (`uv run pytest`, `uv run ruff check .`).
- Note any hardware or emulator verification you performed.

## Project layout

| Path | Purpose |
|---|---|
| `src/emulens/ocr/` | OCR engine and pluggable providers |
| `src/emulens/scheduler/` | Bounded task queue and batch operations |
| `src/emulens/vision/` | Keyword locating and text ordering |
| `src/emulens/adb_capture.py` | Device listing, info and screenshots |
| `src/emulens/ocr_server.py` | FastAPI service |
| `src/emulens/mcp_server.py` | MCP stdio server |
| `src/emulens/sdk.py` | Python SDK |
| `tests/unit/` | Mocked unit tests (fast) |
| `tests/integration/` | Real-model OCR test (opt-in) |
| `docs/` | Architecture, API, MCP and configuration docs |