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
    "tap",
    "tap_text",
    "swipe",
    "type_text",
    "keyevent",
    "run_flow",
    "list_flows",
    "read_flow",
    "write_flow",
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


def test_tap_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_tap",
        lambda serial, x, y: {"serial": serial, "x": x, "y": y, "status": "success"},
    )

    assert server_module.tap("emulator-5554", 10, 20)["x"] == 10


def test_tap_text_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_tap_text",
        lambda serial, keyword, **kwargs: {"serial": serial, "keyword": keyword},
    )

    assert server_module.tap_text("emulator-5554", "确定") == {
        "serial": "emulator-5554",
        "keyword": "确定",
    }


def test_run_flow_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "run_flow_file",
        lambda path, **kwargs: {"status": "success", "path": path, **kwargs},
    )

    result = server_module.run_flow("flows/a.yaml", serial="s", variables={"k": "v"})

    assert result["status"] == "success"
    assert result["serial"] == "s"
    assert result["variables"] == {"k": "v"}


def test_flow_library_tools_delegate(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(server_module, "list_flow_files", lambda: ["a.yaml"])
    monkeypatch.setattr(server_module, "read_flow_text", lambda path: "content")
    monkeypatch.setattr(
        server_module, "save_flow", lambda path, content: {"path": path}
    )

    assert server_module.list_flows() == {"flows": ["a.yaml"]}
    assert server_module.read_flow("a.yaml") == {
        "path": "a.yaml",
        "content": "content",
    }
    assert server_module.write_flow("a.yaml", "content") == {"path": "a.yaml"}


def test_swipe_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_swipe",
        lambda serial, x1, y1, x2, y2, **kwargs: {
            "serial": serial,
            "from": [x1, y1],
            "to": [x2, y2],
            "duration_ms": kwargs.get("duration_ms", 300),
        },
    )

    result = server_module.swipe("emulator-5554", 1, 2, 3, 4, duration_ms=500)

    assert result["from"] == [1, 2]
    assert result["duration_ms"] == 500


def test_type_text_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_type_text",
        lambda serial, text: {"serial": serial, "text": text},
    )

    assert server_module.type_text("emulator-5554", "你好")["text"] == "你好"


def test_keyevent_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_keyevent",
        lambda serial, key: {"serial": serial, "key": key},
    )

    assert server_module.keyevent("emulator-5554", "back")["key"] == "back"
