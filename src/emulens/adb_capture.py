"""ADB device listing and screenshot capture."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def _run_adb(*args: str, timeout: int = 20) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["adb", *args],
            check=True,
            capture_output=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "找不到 adb。请安装 Android Platform Tools 并将 adb 加入 PATH。"
        ) from exc
    except subprocess.CalledProcessError as exc:
        message = exc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ADB 命令失败：{message or exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ADB 命令超时（{timeout}s）") from exc


def list_devices() -> list[dict[str, str]]:
    result = _run_adb("devices", "-l")
    lines = result.stdout.decode("utf-8", errors="replace").splitlines()[1:]
    devices = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 2:
            devices.append({
                "serial": parts[0],
                "state": parts[1],
                "details": " ".join(parts[2:]),
            })
    return devices


def capture_screenshot(serial: str, output: str | Path, timeout: int = 30) -> Path:
    target = Path(output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    result = _run_adb("-s", serial, "exec-out", "screencap", "-p", timeout=timeout)
    if not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("ADB 返回内容不是有效 PNG 截图")
    target.write_bytes(result.stdout)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="ADB device screenshot helper")
    parser.add_argument("--list", action="store_true", help="列出已连接设备")
    parser.add_argument("--serial", help="ADB serial，例如 emulator-5554")
    parser.add_argument("--output", default="output/screenshot.png")
    args = parser.parse_args()

    if args.list:
        for device in list_devices():
            print(f'{device["serial"]}\t{device["state"]}\t{device["details"]}')
        return

    if not args.serial:
        parser.error("截图时必须指定 --serial")
    print(capture_screenshot(args.serial, args.output))


if __name__ == "__main__":
    main()
