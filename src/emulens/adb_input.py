"""ADB input actions: tap by coordinates or by recognized text."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any

from emulens.adb_capture import _run_adb, _safe_serial, capture_screenshot
from emulens.config import output_dir as default_output_dir
from emulens.ocr import get_ocr_engine
from emulens.vision.text_locator import MODES, find_text, item_center

_KEYCODES = {
    "back": "KEYCODE_BACK",
    "home": "KEYCODE_HOME",
    "enter": "KEYCODE_ENTER",
    "menu": "KEYCODE_MENU",
    "tab": "KEYCODE_TAB",
}


def tap(serial: str, x: int, y: int, *, timeout: int = 10) -> dict[str, Any]:
    """Tap the given screen coordinates on a device."""
    if x < 0 or y < 0:
        raise ValueError(f"坐标必须为非负整数：({x}, {y})")
    _run_adb("-s", serial, "shell", "input", "tap", str(x), str(y), timeout=timeout)
    return {"serial": serial, "x": x, "y": y, "status": "success"}


def tap_text(
    serial: str,
    keyword: str,
    *,
    mode: str = "contains",
    ignore_case: bool = False,
    min_confidence: float | None = None,
    region: tuple[int, int, int, int] | None = None,
    output_dir: str | Path | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Capture the device, locate keyword and tap the first match center."""
    if mode not in MODES:
        raise ValueError(f"未知匹配模式：{mode}")

    root = Path(output_dir) if output_dir is not None else default_output_dir()
    target = root / f"{_safe_serial(serial)}.png"
    image = capture_screenshot(serial, target, timeout=timeout)
    result = get_ocr_engine().predict(
        image,
        device={"serial": serial},
        region=region,
    )
    matches = find_text(
        result["ocr"]["items"],
        keyword,
        mode=mode,
        ignore_case=ignore_case,
        min_confidence=min_confidence,
    )

    for match in matches:
        center = item_center(match)
        if center:
            x, y = center
            tap(serial, x, y)
            return {
                "serial": serial,
                "keyword": keyword,
                "text": match["text"],
                "x": x,
                "y": y,
                "status": "success",
            }
    raise RuntimeError(f"未找到文本：{keyword}")


def swipe(
    serial: str,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    *,
    duration_ms: int = 300,
    timeout: int = 10,
) -> dict[str, Any]:
    """Swipe from (x1, y1) to (x2, y2) over duration_ms."""
    if min(x1, y1, x2, y2) < 0:
        raise ValueError(f"坐标必须为非负整数：({x1}, {y1}) → ({x2}, {y2})")
    if duration_ms < 0:
        raise ValueError(f"duration_ms 不能为负数：{duration_ms}")
    _run_adb(
        "-s",
        serial,
        "shell",
        "input",
        "swipe",
        str(x1),
        str(y1),
        str(x2),
        str(y2),
        str(duration_ms),
        timeout=timeout,
    )
    return {
        "serial": serial,
        "from": [x1, y1],
        "to": [x2, y2],
        "duration_ms": duration_ms,
        "status": "success",
    }


def type_text(serial: str, text: str, *, timeout: int = 10) -> dict[str, Any]:
    """Type text; non-ASCII input goes through the ADBKeyboard broadcast."""
    if not text:
        raise ValueError("输入文本不能为空")
    if text.isascii():
        escaped = text.replace(" ", "%s")
        _run_adb(
            "-s",
            serial,
            "shell",
            f"input text {shlex.quote(escaped)}",
            timeout=timeout,
        )
        method = "input"
    else:
        if not _has_adb_keyboard(serial, timeout):
            raise RuntimeError(
                "输入非 ASCII 文本需要安装并启用 ADBKeyboard："
                "APK 见 examples/ime/，运行 scripts/setup-adbkeyboard.sh <serial>"
            )
        _run_adb(
            "-s",
            serial,
            "shell",
            f"am broadcast -a ADB_INPUT_TEXT --es msg {shlex.quote(text)}",
            timeout=timeout,
        )
        method = "adbkeyboard"
    return {
        "serial": serial,
        "text": text,
        "input": method,
        "status": "success",
    }


def _has_adb_keyboard(serial: str, timeout: int) -> bool:
    output = _run_adb(
        "-s",
        serial,
        "shell",
        "settings",
        "get",
        "secure",
        "default_input_method",
        timeout=timeout,
    ).stdout
    return "com.android.adbkeyboard/.AdbIME" in output.decode(
        "utf-8", errors="replace"
    )


def keyevent(serial: str, key: str | int, *, timeout: int = 10) -> dict[str, Any]:
    """Send an Android key event by name (back/home/enter...) or code."""
    code = _KEYCODES.get(str(key).lower(), str(key))
    if not (code.isdigit() or code.startswith("KEYCODE_")):
        raise ValueError(f"未知按键：{key}")
    _run_adb("-s", serial, "shell", "input", "keyevent", code, timeout=timeout)
    return {"serial": serial, "key": code, "status": "success"}


def clear_text(serial: str, count: int = 32, *, timeout: int = 10) -> dict[str, Any]:
    """Move the cursor to the end and delete backwards count times in one adb call."""
    if count < 0:
        raise ValueError("count 不能为负数")
    codes = ["KEYCODE_MOVE_END", *(["KEYCODE_DEL"] * count)]
    _run_adb("-s", serial, "shell", "input", "keyevent", *codes, timeout=timeout)
    return {"serial": serial, "count": count, "status": "success"}


def launch_app(serial: str, package: str, *, timeout: int = 20) -> dict[str, Any]:
    """Launch a package: resolve its launcher activity, fall back to monkey."""
    if not package:
        raise ValueError("package 不能为空")
    component = _resolve_launcher(serial, package, timeout)
    if component:
        _run_adb("-s", serial, "shell", "am", "start", "-n", component, timeout=timeout)
    else:
        _run_adb(
            "-s",
            serial,
            "shell",
            "monkey",
            "-p",
            package,
            "-c",
            "android.intent.category.LAUNCHER",
            "1",
            timeout=timeout,
        )
    return {
        "serial": serial,
        "package": package,
        "component": component,
        "status": "success",
    }


def _resolve_launcher(serial: str, package: str, timeout: int) -> str | None:
    try:
        output = _run_adb(
            "-s",
            serial,
            "shell",
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "-c",
            "android.intent.category.LAUNCHER",
            package,
            timeout=timeout,
        ).stdout
    except RuntimeError:
        return None

    lines = [line.strip() for line in output.decode("utf-8", errors="replace").splitlines()]
    for line in reversed(lines):
        if "/" in line:
            return line
    return None