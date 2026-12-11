from __future__ import annotations

import pytest

import emulens.emulator_manager as manager_module
from emulens.emulator_manager import EmulatorManager

DEVICES = [
    {"serial": "emulator-5554", "state": "device", "details": ""},
    {"serial": "192.168.1.2:5555", "state": "offline", "details": ""},
]


@pytest.fixture
def manager(monkeypatch) -> EmulatorManager:
    monkeypatch.setattr(manager_module, "list_devices", lambda: DEVICES)
    return EmulatorManager()


def test_devices_filters_online(manager: EmulatorManager) -> None:
    assert [item["serial"] for item in manager.devices()] == ["emulator-5554"]
    assert len(manager.devices(online_only=False)) == 2


def test_info_returns_details_for_online_device(manager, monkeypatch) -> None:
    monkeypatch.setattr(
        manager_module,
        "get_device_info",
        lambda serial: {"serial": serial, "model": "Pixel 8"},
    )

    assert manager.info("emulator-5554")["model"] == "Pixel 8"


def test_info_rejects_offline_device(manager) -> None:
    with pytest.raises(RuntimeError, match="未连接或未授权"):
        manager.info("192.168.1.2:5555")


def test_capture_many_defaults_to_online_devices(manager, monkeypatch) -> None:
    captured: dict = {}

    def fake_capture(serials, output_dir="output/captures"):
        captured["serials"] = serials
        captured["output_dir"] = output_dir
        return []

    monkeypatch.setattr(manager_module, "capture_screenshots", fake_capture)

    assert manager.capture_many(output_dir="custom") == []
    assert captured == {"serials": ["emulator-5554"], "output_dir": "custom"}


def test_capture_many_passes_explicit_serials(manager, monkeypatch) -> None:
    captured: dict = {}

    def fake_capture(serials, output_dir="output/captures"):
        captured["serials"] = serials
        return []

    monkeypatch.setattr(manager_module, "capture_screenshots", fake_capture)

    manager.capture_many(["a", "b"])
    assert captured["serials"] == ["a", "b"]