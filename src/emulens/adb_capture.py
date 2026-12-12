"""ADB device listing and screenshot capture."""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import time
from pathlib import Path

from emulens.config import output_dir as default_output_dir

logger = logging.getLogger("emulens.adb")

_GETPROP_RE = re.compile(r"^\[([^\]]+)\]: \[(.*)\]$")
_UNSAFE_SERIAL_RE = re.compile(r"[^A-Za-z0-9._-]")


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


def _parse_getprop(output: bytes) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in output.decode("utf-8", errors="replace").splitlines():
        match = _GETPROP_RE.match(line.strip())
        if match:
            props[match.group(1)] = match.group(2)
    return props


def get_device_info(serial: str) -> dict[str, str | None]:
    props = _parse_getprop(_run_adb("-s", serial, "shell", "getprop").stdout)

    resolution = None
    wm_output = _run_adb("-s", serial, "shell", "wm", "size").stdout.decode(
        "utf-8", errors="replace"
    )
    for line in wm_output.splitlines():
        line = line.strip()
        if line.startswith("Physical size:"):
            resolution = line.split(":", 1)[1].strip() or None
            break

    return {
        "serial": serial,
        "model": props.get("ro.product.model"),
        "android_version": props.get("ro.build.version.release"),
        "sdk": props.get("ro.build.version.sdk"),
        "resolution": resolution,
    }


def _safe_serial(serial: str) -> str:
    return _UNSAFE_SERIAL_RE.sub("_", serial)


def get_screen_size(serial: str, timeout: int = 20) -> tuple[int, int]:
    """Return the effective screen size, preferring the override size."""
    output = _run_adb("-s", serial, "shell", "wm", "size", timeout=timeout).stdout.decode(
        "utf-8", errors="replace"
    )
    physical = None
    override = None
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("Physical size:"):
            physical = line.split(":", 1)[1].strip()
        elif line.startswith("Override size:"):
            override = line.split(":", 1)[1].strip()

    value = override or physical
    if not value:
        raise RuntimeError(f"无法读取设备分辨率：{serial}")
    width, height = value.lower().split("x", 1)
    return int(width), int(height)


def capture_screenshots(
    serials: list[str],
    output_dir: str | Path | None = None,
    timeout: int = 30,
) -> list[dict[str, str]]:
    """Capture each device independently; one failure never stops the others."""
    root = Path(output_dir) if output_dir is not None else default_output_dir() / "captures"
    results: list[dict[str, str]] = []
    for serial in serials:
        target = root / f"{_safe_serial(serial)}.png"
        start = time.perf_counter()
        try:
            path = capture_screenshot(serial, target, timeout=timeout)
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.warning("截图失败 serial=%s 耗时=%.0fms：%s", serial, elapsed, exc)
            results.append({"serial": serial, "status": "error", "error": str(exc)})
        else:
            elapsed = (time.perf_counter() - start) * 1000
            logger.info("截图成功 serial=%s 耗时=%.0fms 路径=%s", serial, elapsed, path)
            results.append({"serial": serial, "status": "success", "path": str(path)})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="ADB device screenshot helper")
    parser.add_argument("--list", action="store_true", help="列出已连接设备")
    parser.add_argument("--info", metavar="SERIAL", help="输出设备信息 JSON")
    parser.add_argument(
        "--all",
        action="store_true",
        help="截图所有在线设备到 <EMULENS_OUTPUT_DIR>/captures/",
    )
    parser.add_argument("--serial", help="ADB serial，例如 emulator-5554")
    parser.add_argument(
        "--output",
        default=None,
        help="截图保存路径（默认 <EMULENS_OUTPUT_DIR>/screenshot.png）",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="输出截图任务日志")
    args = parser.parse_args()

    if args.verbose:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )

    if args.list:
        for device in list_devices():
            print(f'{device["serial"]}\t{device["state"]}\t{device["details"]}')
        return

    if args.info:
        print(json.dumps(get_device_info(args.info), ensure_ascii=False, indent=2))
        return

    if args.all:
        serials = [device["serial"] for device in list_devices() if device["state"] == "device"]
        for item in capture_screenshots(serials):
            if item["status"] == "success":
                print(f'{item["serial"]}\t{item["path"]}')
            else:
                print(f'{item["serial"]}\tERROR\t{item["error"]}')
        return

    if not args.serial:
        parser.error("截图时必须指定 --serial 或 --all")
    target = Path(args.output) if args.output else default_output_dir() / "screenshot.png"
    print(capture_screenshot(args.serial, target))


if __name__ == "__main__":
    main()
