#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null 2>&1 || { echo "uv 未安装，请先安装 uv"; exit 1; }
uv python pin 3.12
uv venv
uv sync
echo
echo "初始化完成。运行：uv run emulens-ocr tests/fixtures/test.png"