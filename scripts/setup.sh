#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null 2>&1 || { echo "uv 未安装，请先安装 uv"; exit 1; }
uv python pin 3.12
uv venv
uv sync
if [ ! -d flows/example ]; then
  mkdir -p flows
  cp -R examples/flows flows/example
  echo "已复制示例流程到 flows/example/"
fi
echo
echo "可选（中文输入）：运行 examples/ime 中的 ADBKeyboard 安装脚本："
echo "  bash scripts/setup-adbkeyboard.sh <serial>"
echo
echo "初始化完成。运行：uv run emulens-ocr tests/fixtures/test.png"