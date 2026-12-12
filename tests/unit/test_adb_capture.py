from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import pytest

from emulens.adb_capture import (
    capture_screenshot,
    capture_screenshots,
    get_device_info,
    get_screen_size,
    list_devices,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"fake-image-data"


def _completed(stdout: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(["adb"], 0, stdout, b"")


def test_list_devices_parses_adb_output(monkeypatch) -> None:
    output = (
        b"List of devices attached\n"
        b"emulator-5554\tdevice product:sdk_gphone model:Pixel\n"
        b"192.168.1.2:5555\toffline\n"
    )
    monkeypatch.setattr("emulens.adb_capture.subprocess.run", lambda *a, **k: _completed(output))

    assert list_devices() == [
        {
            "serial": "emulator-5554",
            "state": "device",
            "details": "product:sdk_gphone model:Pixel",
        },
        {"serial": "192.168.1.2:5555", "state": "offline", "details": ""},
    ]


def test_capture_screenshot_writes_png(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("emulens.adb_capture.subprocess.run", lambda *a, **k: _completed(PNG))

    target = capture_screenshot("emulator-5554", tmp_path / "shots" / "screen.png")

    assert target.read_bytes() == PNG


def test_capture_screenshot_rejects_non_png(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "emulens.adb_capture.subprocess.run",
        lambda *a, **k: _completed(b"error: device offline"),
    )

    with pytest.raises(RuntimeError, match="不是有效 PNG"):
        capture_screenshot("emulator-5554", tmp_path / "screen.png")


def test_missing_adb_binary_raises_readable_error(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("emulens.adb_capture.subprocess.run", boom)

    with pytest.raises(RuntimeError, match="找不到 adb"):
        list_devices()

GETPROP = (
    b"[ro.product.model]: [Pixel 8]\n"
    b"[ro.build.version.release]: [15]\n"
    b"[ro.build.version.sdk]: [35]\n"
)
WM_SIZE = b"Physical size: 1080x2400\nOverride size: 720x1600\n"


def _router(*args, **kwargs):
    command = args[0]
    if "getprop" in command:
        return _completed(GETPROP)
    if "wm" in command:
        return _completed(WM_SIZE)
    if "screencap" in command:
        if "192.168.1.2:5555" in command:
            raise subprocess.CalledProcessError(1, command, b"", b"error: device offline")
        return _completed(PNG)
    raise AssertionError(f"unexpected adb command: {command}")


def test_get_device_info_parses_props_and_resolution(monkeypatch) -> None:
    monkeypatch.setattr("emulens.adb_capture.subprocess.run", _router)

    assert get_device_info("emulator-5554") == {
        "serial": "emulator-5554",
        "model": "Pixel 8",
        "android_version": "15",
        "sdk": "35",
        "resolution": "1080x2400",
    }


def test_get_device_info_missing_values_are_none(monkeypatch) -> None:
    def runner(*args, **kwargs):
        if "getprop" in args[0]:
            return _completed(b"[ro.product.model]: [Pixel 8]\n")
        return _completed(b"")

    monkeypatch.setattr("emulens.adb_capture.subprocess.run", runner)

    info = get_device_info("emulator-5554")
    assert info["model"] == "Pixel 8"
    assert info["android_version"] is None
    assert info["resolution"] is None


def test_get_screen_size_prefers_override(monkeypatch) -> None:
    output = b"Physical size: 1080x2400\nOverride size: 720x1600\n"
    monkeypatch.setattr(
        "emulens.adb_capture.subprocess.run", lambda *a, **k: _completed(output)
    )

    assert get_screen_size("emulator-5554") == (720, 1600)


def test_get_screen_size_falls_back_to_physical(monkeypatch) -> None:
    monkeypatch.setattr(
        "emulens.adb_capture.subprocess.run",
        lambda *a, **k: _completed(b"Physical size: 720x1280\n"),
    )

    assert get_screen_size("emulator-5554") == (720, 1280)


def test_get_screen_size_missing_raises(monkeypatch) -> None:
    monkeypatch.setattr(
        "emulens.adb_capture.subprocess.run", lambda *a, **k: _completed(b"")
    )

    with pytest.raises(RuntimeError, match="分辨率"):
        get_screen_size("emulator-5554")


def test_capture_screenshots_isolates_failures(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("emulens.adb_capture.subprocess.run", _router)

    results = capture_screenshots(
        ["emulator-5554", "192.168.1.2:5555"], output_dir=tmp_path
    )

    assert results[0]["status"] == "success"
    assert Path(results[0]["path"]) == tmp_path / "emulator-5554.png"
    assert Path(results[0]["path"]).read_bytes() == PNG
    assert results[1]["status"] == "error"
    assert "offline" in results[1]["error"]


def test_capture_screenshots_handles_empty_list(tmp_path: Path) -> None:
    assert capture_screenshots([], output_dir=tmp_path) == []


def test_capture_screenshots_logs_each_task(monkeypatch, tmp_path: Path, caplog) -> None:
    monkeypatch.setattr("emulens.adb_capture.subprocess.run", _router)

    with caplog.at_level(logging.INFO, logger="emulens.adb"):
        capture_screenshots(["emulator-5554", "192.168.1.2:5555"], output_dir=tmp_path)

    messages = [record.getMessage() for record in caplog.records]
    assert any("emulator-5554" in m and "成功" in m and "ms" in m for m in messages)
    assert any("192.168.1.2:5555" in m and "失败" in m and "ms" in m for m in messages)


def test_capture_screenshots_uses_output_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr(
        "emulens.adb_capture.subprocess.run", lambda *a, **k: _completed(PNG)
    )

    results = capture_screenshots(["emulator-5554"])

    assert Path(results[0]["path"]).parent == tmp_path / "out" / "captures"
