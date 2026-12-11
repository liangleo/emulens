from __future__ import annotations

import asyncio

from emulens.mcp_server import mcp

EXPECTED = {
    "list_devices",
    "get_device_info",
    "capture_screen",
    "ocr_image",
    "ocr_device",
    "ocr_batch",
    "find_text",
    "find_text_coordinates",
    "get_task_status",
}


def test_mcp_exposes_roadmap_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = {tool.name for tool in tools}

    assert EXPECTED <= names
    assert "adb_list_devices" not in names
    assert "ocr_capture" not in names

def test_list_devices_wraps_devices(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module, "adb_list_devices", lambda: [{"serial": "a", "state": "device"}]
    )

    assert server_module.list_devices() == {
        "devices": [{"serial": "a", "state": "device"}]
    }


def test_find_text_coordinates_wraps_centers(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "_find",
        lambda *args, **kwargs: [{"center": [1, 2]}, {"center": None}],
    )

    assert server_module.find_text_coordinates("x.png", "y") == {"coordinates": [[1, 2]]}
