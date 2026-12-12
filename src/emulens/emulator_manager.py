"""Convenience manager for connected Android emulators/devices."""

from __future__ import annotations

from pathlib import Path

from emulens.adb_capture import (
    capture_screenshot,
    capture_screenshots,
    get_device_info,
    list_devices,
)
from emulens.config import output_dir as default_output_dir


class EmulatorManager:
    def devices(self, online_only: bool = True) -> list[dict[str, str]]:
        devices = list_devices()
        if online_only:
            return [item for item in devices if item["state"] == "device"]
        return devices

    def require_device(self, serial: str) -> dict[str, str]:
        for device in self.devices(online_only=False):
            if device["serial"] == serial and device["state"] == "device":
                return device
        raise RuntimeError(f"设备未连接或未授权：{serial}")

    def capture(self, serial: str, output: str | Path | None = None):
        self.require_device(serial)
        target = (
            Path(output) if output is not None else default_output_dir() / "screenshot.png"
        )
        return capture_screenshot(serial, target)

    def info(self, serial: str) -> dict[str, str | None]:
        self.require_device(serial)
        return get_device_info(serial)

    def capture_many(
        self,
        serials: list[str] | None = None,
        output_dir: str | Path | None = None,
    ) -> list[dict[str, str]]:
        if serials is None:
            serials = [device["serial"] for device in self.devices()]
        return capture_screenshots(serials, output_dir=output_dir)