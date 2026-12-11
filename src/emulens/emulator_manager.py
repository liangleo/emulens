"""Convenience manager for connected Android emulators/devices."""

from __future__ import annotations

from emulens.adb_capture import (
    capture_screenshot,
    capture_screenshots,
    get_device_info,
    list_devices,
)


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

    def capture(self, serial: str, output: str = "output/screenshot.png"):
        self.require_device(serial)
        return capture_screenshot(serial, output)

    def info(self, serial: str) -> dict[str, str | None]:
        self.require_device(serial)
        return get_device_info(serial)

    def capture_many(
        self,
        serials: list[str] | None = None,
        output_dir: str = "output/captures",
    ) -> list[dict[str, str]]:
        if serials is None:
            serials = [device["serial"] for device in self.devices()]
        return capture_screenshots(serials, output_dir=output_dir)