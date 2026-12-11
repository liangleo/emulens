"""MCP server exposing local PaddleOCR and ADB screenshot tools over stdio."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from emulens.adb_capture import (
    capture_screenshot,
    list_devices,
)
from emulens.adb_capture import get_device_info as adb_device_info
from emulens.ocr import get_ocr_engine

mcp = FastMCP("emulens")


def _predict(image: str | Path, device: dict[str, str] | None = None) -> dict:
    return get_ocr_engine().predict(image, device=device)


@mcp.tool()
def ocr_image(path: str) -> dict:
    """识别本地图片中的文字，返回文本、置信度和坐标框。"""
    return _predict(path)


@mcp.tool()
def adb_list_devices() -> list[dict[str, str]]:
    """列出已连接的 ADB 设备。"""
    return list_devices()


@mcp.tool()
def get_device_info(serial: str) -> dict:
    """获取设备型号、分辨率与 Android 版本（serial 例如 emulator-5554）。"""
    return adb_device_info(serial)


@mcp.tool()
def ocr_capture(serial: str) -> dict:
    """截取指定 Android 设备屏幕并识别文字（serial 例如 emulator-5554）。"""
    target = Path("output") / f"{serial.replace(':', '_')}_capture.png"
    return _predict(capture_screenshot(serial, target), device={"serial": serial})


def main() -> None:
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()