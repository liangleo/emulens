from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from emulens.adb_capture import capture_screenshot, list_devices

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