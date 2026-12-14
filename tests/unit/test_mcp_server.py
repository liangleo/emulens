from __future__ import annotations

import asyncio
from pathlib import Path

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
    "clear_text",
    "launch_app",
    "run_flow",
    "list_flows",
    "read_flow",
    "write_flow",
    "flow_guide",
    "promote_screen_reference",
    "read_screenshot",
    "find_image",
    "tap_image",
    "crop_screenshot",
    "submit_flow",
    "cancel_task",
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


class _RegionEngine:
    def __init__(self) -> None:
        self.regions: list[tuple[int, int, int, int] | None] = []

    def predict(self, image, device=None, region=None) -> dict:
        self.regions.append(region)
        return {
            "ocr": {
                "items": [
                    {
                        "text": "游戏",
                        "confidence": 0.99,
                        "bbox": [[0, 0], [10, 0], [10, 10], [0, 10]],
                        "center": [5, 5],
                    }
                ]
            }
        }


def test_find_text_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    engine = _RegionEngine()
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    result = server_module.find_text("a.png", "游戏", region=[0, 0, 100, 50])

    assert engine.regions == [(0, 0, 100, 50)]
    assert result["matches"][0]["center"] == [5, 5]


def test_find_text_coordinates_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    engine = _RegionEngine()
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    server_module.find_text_coordinates("a.png", "游戏", region=[1, 2, 30, 40])

    assert engine.regions == [(1, 2, 30, 40)]


def test_find_text_rejects_bad_region() -> None:
    import pytest

    import emulens.mcp_server as server_module

    with pytest.raises(ValueError, match="region 需要"):
        server_module.find_text("a.png", "游戏", region=[0, 0, 100])


def test_tap_text_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    captured: dict = {}

    def fake(serial, keyword, **kwargs):
        captured.update(kwargs)
        return {"status": "success"}

    monkeypatch.setattr(server_module, "adb_tap_text", fake)

    server_module.tap_text("emulator-5554", "确定", region=[0, 0, 10, 10])

    assert captured["region"] == (0, 0, 10, 10)


def test_clear_text_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_clear_text",
        lambda serial, count=32: {"serial": serial, "count": count},
    )

    assert server_module.clear_text("emulator-5554", 5)["count"] == 5


def test_launch_app_tool_delegates(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "adb_launch_app",
        lambda serial, package: {"serial": serial, "package": package},
    )

    assert server_module.launch_app("emulator-5554", "com.example.app")["package"] == (
        "com.example.app"
    )


def test_ocr_device_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    engine = _RegionEngine()
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, target: target
    )

    result = server_module.ocr_device("emulator-5554", region=[0, 0, 100, 50])

    assert engine.regions == [(0, 0, 100, 50)]
    assert result["ocr"]["items"][0]["text"] == "游戏"


def test_ocr_device_rejects_bad_region() -> None:
    import pytest

    import emulens.mcp_server as server_module

    with pytest.raises(ValueError, match="region 需要"):
        server_module.ocr_device("emulator-5554", region=[0, 0, 100])


def test_ocr_image_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    engine = _RegionEngine()
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    server_module.ocr_image("a.png", region=[0, 0, 10, 10])

    assert engine.regions == [(0, 0, 10, 10)]


def test_ocr_batch_passes_region(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    captured: dict = {}

    def fake_submit(scheduler, serials, *, region=None):
        captured.update(serials=serials, region=region)
        return ["t1"]

    monkeypatch.setattr(server_module, "get_scheduler", lambda: object())
    monkeypatch.setattr(server_module, "submit_batch", fake_submit)

    result = server_module.ocr_batch(["a"], region=[0, 0, 10, 10])

    assert result == {"status": "queued", "task_ids": ["t1"]}
    assert captured["region"] == (0, 0, 10, 10)


def test_flow_guide_covers_all_actions() -> None:
    import emulens.mcp_server as server_module
    from emulens.flows.runner import ACTIONS

    guide = server_module.flow_guide()
    missing = {action for action in ACTIONS if action not in guide}
    assert not missing, f"flow_guide 缺少动作说明：{sorted(missing)}"
    for hint in ("region", "when_text", "while_text", "cache", "resolution", "variables"):
        assert hint in guide, f"flow_guide 缺少说明：{hint}"


def test_instructions_point_to_flow_guide() -> None:
    assert "flow_guide" in mcp.instructions
    assert "promote_screen_reference" in mcp.instructions
    assert "read_screenshot" in mcp.instructions
    assert "find_image" in mcp.instructions
    assert "crop_screenshot" in mcp.instructions
    assert "submit_flow" in mcp.instructions
    assert "cancel_task" in mcp.instructions


def test_capture_screen_defaults_to_output(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.chdir(tmp_path)

    def fake_capture(serial, target):
        return Path(target).resolve()

    monkeypatch.setattr(server_module, "capture_screenshot", fake_capture)

    result = server_module.capture_screen("emulator-5554")

    assert result["path"] == str(tmp_path / "output" / "emulator-5554.png")


def test_capture_screen_writes_inside_flows_directory(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    flows = tmp_path / "flows"
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    def fake_capture(serial, target):
        return Path(target).resolve()

    monkeypatch.setattr(server_module, "capture_screenshot", fake_capture)

    result = server_module.capture_screen("s", "starwars/screens/main.png")

    assert result["path"] == str(flows / "starwars" / "screens" / "main.png")


def test_capture_screen_rejects_paths_outside_flows(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, target: Path(target)
    )

    with pytest.raises(ValueError, match="flows 目录内"):
        server_module.capture_screen("s", "../escape.png")

    with pytest.raises(ValueError, match="必须是 PNG"):
        server_module.capture_screen("s", "starwars/screens/main.jpg")


def test_capture_screen_honors_output_env(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, target: Path(target).resolve()
    )

    result = server_module.capture_screen("emulator-5554")

    assert result["path"] == str(tmp_path / "out" / "emulator-5554.png")


def test_ocr_device_honors_output_env(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    seen: dict = {}

    def fake_capture(serial, target):
        seen["target"] = Path(target)
        return tmp_path / "shot.png"

    monkeypatch.setattr(server_module, "capture_screenshot", fake_capture)
    monkeypatch.setattr(server_module, "_predict", lambda *args, **kwargs: {"ok": True})

    server_module.ocr_device("emulator-5554")

    assert seen["target"] == tmp_path / "out" / "emulator-5554.png"


def test_run_flow_resolves_relative_path_against_flows_dir(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    flows = tmp_path / "flows"
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    captured: dict = {}

    def fake_run(path, **kwargs):
        captured.update(path=Path(path), **kwargs)
        return {"status": "success"}

    monkeypatch.setattr(server_module, "run_flow_file", fake_run)

    server_module.run_flow("starwars/demo.yaml", "emulator-5554")

    assert captured["path"] == flows / "starwars" / "demo.yaml"
    assert captured["serial"] == "emulator-5554"


def test_run_flow_rejects_paths_outside_flows(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module
    from emulens.flows.runner import FlowError

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))

    with pytest.raises(FlowError, match="flows 目录内"):
        server_module.run_flow("../evil.yaml", "s")


def test_submit_flow_queues_background_task(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    flows = tmp_path / "flows"
    flow = flows / "starwars" / "demo.yaml"
    flow.parent.mkdir(parents=True)
    flow.write_text("name: demo\nsteps:\n  - action: sleep\n    seconds: 0\n")
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    captured: dict = {}

    class FakeScheduler:
        def submit(self, kind, fn, *, device=None, max_retries=1):
            captured.update(kind=kind, fn=fn, device=device, max_retries=max_retries)
            return "task-1"

    monkeypatch.setattr(server_module, "get_scheduler", lambda: FakeScheduler())
    reports: list = []

    def fake_run(path, **kwargs):
        reports.append({"path": path, **kwargs})
        return {"status": "success"}

    monkeypatch.setattr(server_module, "run_flow_file", fake_run)

    result = server_module.submit_flow("starwars/demo.yaml", "s", {"k": "v"})

    assert result == {"status": "queued", "task_id": "task-1"}
    assert captured["kind"] == "flow"
    assert captured["device"] == {"serial": "s"}
    assert captured["max_retries"] == 0
    assert captured["fn"]() == {"status": "success"}
    assert reports == [{"path": flow, "serial": "s", "variables": {"k": "v"}}]


def test_submit_flow_rejects_outside_library(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module
    from emulens.flows.runner import FlowError

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))
    calls: list = []

    class FakeScheduler:
        def submit(self, *args, **kwargs):
            calls.append(args)

    monkeypatch.setattr(server_module, "get_scheduler", lambda: FakeScheduler())

    with pytest.raises(FlowError, match="flows 目录内"):
        server_module.submit_flow("../evil.yaml", "s")
    assert calls == []


def test_submit_flow_requires_existing_file(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module
    from emulens.flows.runner import FlowError

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))

    with pytest.raises(FlowError, match="流程文件不存在"):
        server_module.submit_flow("starwars/nope.yaml", "s")


def test_cancel_task_returns_status(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    cancelled: list = []

    class FakeScheduler:
        def cancel(self, task_id):
            cancelled.append(task_id)
            return True

        def get(self, task_id):
            return {"task_id": task_id, "status": "cancelled"}

    monkeypatch.setattr(server_module, "get_scheduler", lambda: FakeScheduler())

    result = server_module.cancel_task("task-1")

    assert result == {"task_id": "task-1", "cancelled": True, "status": "cancelled"}
    assert cancelled == ["task-1"]


def _png(tmp_path) -> Path:
    path = tmp_path / "shot.png"
    path.write_bytes(b"\x89PNG-candidate")
    return path


def test_promote_screen_reference_copies_into_flows(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    source = out / "flows" / "run-3.png"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"\x89PNG-candidate")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.promote_screen_reference(
        "flows/run-3.png", "starwars", "main.png"
    )

    target = flows / "starwars" / "screens" / "main.png"
    assert result == {
        "source": str(source),
        "path": str(target),
        "replaced": False,
    }
    assert target.read_bytes() == source.read_bytes()


def test_promote_screen_reference_reports_overwrite(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    source = out / "shot.png"
    out.mkdir()
    source.write_bytes(b"\x89PNG-new")
    target = flows / "starwars" / "screens" / "main.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"\x89PNG-old")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.promote_screen_reference("shot.png", "starwars", "main")

    assert result["replaced"] is True
    assert target.read_bytes() == b"\x89PNG-new"


def test_promote_screen_reference_rejects_bad_paths(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    (out / "shot.png").write_bytes(b"\x89PNG")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="output 目录内"):
        server_module.promote_screen_reference("../escape.png", "starwars", "main")
    with pytest.raises(ValueError, match="文件名"):
        server_module.promote_screen_reference("shot.png", "starwars", "../main")
    with pytest.raises(ValueError, match="flows 目录内"):
        server_module.promote_screen_reference("shot.png", "../escape", "main")
    with pytest.raises(ValueError, match="不存在"):
        server_module.promote_screen_reference("missing.png", "starwars", "main")


def test_read_screenshot_returns_flow_png(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    target = flows / "starwars" / "screens" / "main.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"\x89PNG-reference")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    image = server_module.read_screenshot("starwars/screens/main.png")

    assert image.path == target
    assert image.to_image_content().mimeType == "image/png"


def test_read_screenshot_prefers_output_and_allows_absolute(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    target = out / "flows" / "run-1.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"\x89PNG-run")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    assert server_module.read_screenshot("flows/run-1.png").path == target
    assert server_module.read_screenshot(str(target)).path == target


def test_read_screenshot_rejects_bad_paths(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    (out / "shot.jpg").write_bytes(b"\xff\xd8")
    outside = tmp_path / "secret.png"
    outside.write_bytes(b"\x89PNG")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="output 或 flows 目录内"):
        server_module.read_screenshot(str(outside))
    with pytest.raises(ValueError, match="必须是 PNG"):
        server_module.read_screenshot("shot.jpg")
    with pytest.raises(ValueError, match="不存在"):
        server_module.read_screenshot("missing.png")


def _real_png(path, width=200, height=120, seed=0):
    import cv2
    import numpy as np

    image = np.random.default_rng(seed).integers(0, 256, (height, width, 3), np.uint8)
    cv2.imwrite(str(path), image)
    return image


def test_find_image_matches_template(monkeypatch, tmp_path) -> None:
    import cv2

    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    template = flows / "starwars" / "templates" / "icon.png"
    template.parent.mkdir(parents=True)
    image = _real_png(tmp_path / "screen.png")
    cv2.imwrite(str(template), image[30:70, 50:110])
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    monkeypatch.setattr(
        server_module, "capture_screenshot", _fake_capture(tmp_path / "screen.png")
    )

    result = server_module.find_image("emulator-5554", "starwars/templates/icon.png")

    assert result["found"] is True
    assert result["match"]["bbox"] == [50, 30, 60, 40]
    assert result["screenshot"] == str(out / "emulator-5554.png")


def _fake_capture(source):
    from pathlib import Path

    def fake(serial, target):
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(source).read_bytes())
        return target

    return fake


def test_find_image_reports_miss(monkeypatch, tmp_path) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    template = flows / "templates" / "icon.png"
    template.parent.mkdir(parents=True)
    _real_png(tmp_path / "screen.png")
    _real_png(template, width=20, height=20, seed=9)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))
    monkeypatch.setattr(
        server_module, "capture_screenshot", _fake_capture(tmp_path / "screen.png")
    )

    result = server_module.find_image("s", "templates/icon.png", 0.99)

    assert result["found"] is False
    assert "match" not in result


def test_find_image_validates_before_capture(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "flows"))
    calls = []
    monkeypatch.setattr(server_module, "capture_screenshot", lambda *a, **k: calls.append(a))

    with pytest.raises(ValueError, match="阈值"):
        server_module.find_image("s", "templates/icon.png", 0)
    assert calls == []


def test_tap_image_taps_center(monkeypatch) -> None:
    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "find_image",
        lambda serial, template, threshold=0.8: {
            "found": True,
            "template": "/flows/t.png",
            "screenshot": "/out/s.png",
            "match": {"confidence": 0.97, "center": [11, 22]},
        },
    )
    tapped = []
    monkeypatch.setattr(
        server_module, "adb_tap", lambda serial, x, y: tapped.append((serial, x, y))
    )

    result = server_module.tap_image("s", "templates/t.png")

    assert tapped == [("s", 11, 22)]
    assert result["x"] == 11
    assert result["y"] == 22
    assert result["confidence"] == 0.97


def test_tap_image_raises_when_missing(monkeypatch) -> None:
    import pytest

    import emulens.mcp_server as server_module

    monkeypatch.setattr(
        server_module,
        "find_image",
        lambda serial, template, threshold=0.8: {"found": False, "template": template},
    )

    with pytest.raises(RuntimeError, match="未找到图片"):
        server_module.tap_image("s", "templates/t.png")


def test_image_tools_reject_bad_template_paths(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    flows = tmp_path / "flows"
    (flows / "templates").mkdir(parents=True)
    (flows / "templates" / "icon.jpg").write_bytes(b"x")
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="flows 目录内"):
        server_module.find_image("s", "../escape.png")
    with pytest.raises(ValueError, match="必须是 PNG"):
        server_module.find_image("s", "templates/icon.jpg")
    with pytest.raises(ValueError, match="模板不存在"):
        server_module.find_image("s", "templates/missing.png")


def test_crop_screenshot_writes_template(monkeypatch, tmp_path) -> None:
    import cv2

    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    image = _real_png(out / "shot.png", width=100, height=80)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.crop_screenshot(
        "shot.png", [10, 20, 30, 40], "starwars", "icon.png"
    )

    target = flows / "starwars" / "templates" / "icon.png"
    assert result == {
        "source": str(out / "shot.png"),
        "path": str(target),
        "region": [10, 20, 30, 40],
        "replaced": False,
    }
    cropped = cv2.imread(str(target))
    assert (cropped == image[20:60, 10:40]).all()


def test_crop_screenshot_reports_overwrite_and_accepts_string_region(
    monkeypatch, tmp_path
) -> None:
    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    _real_png(out / "shot.png", width=100, height=80)
    target = flows / "p" / "templates" / "icon.png"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    result = server_module.crop_screenshot("shot.png", "0,0,10,10", "p", "icon")

    assert result["replaced"] is True
    assert result["region"] == [0, 0, 10, 10]


def test_crop_screenshot_rejects_bad_regions_and_names(monkeypatch, tmp_path) -> None:
    import pytest

    import emulens.mcp_server as server_module

    out = tmp_path / "out"
    flows = tmp_path / "flows-root"
    out.mkdir()
    _real_png(out / "shot.png", width=100, height=80)
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(flows))

    with pytest.raises(ValueError, match="超出图片范围"):
        server_module.crop_screenshot("shot.png", [90, 0, 30, 10], "p", "icon")
    with pytest.raises(ValueError, match="大于 0"):
        server_module.crop_screenshot("shot.png", [0, 0, 0, 10], "p", "icon")
    with pytest.raises(ValueError, match="文件名"):
        server_module.crop_screenshot("shot.png", [0, 0, 10, 10], "p", "../icon")
