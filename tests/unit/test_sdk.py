from __future__ import annotations

from pathlib import Path

import pytest

import emulens.sdk as sdk_module
from emulens.sdk import EmuLens


class FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict | None]] = []

    def predict(self, image, device=None, region=None) -> dict:
        self.calls.append((str(image), device, region))
        return {
            "ocr": {
                "items": [
                    {
                        "text": "开始游戏",
                        "confidence": 0.99,
                        "bbox": [[0, 0], [10, 0], [10, 10], [0, 10]],
                        "center": [5, 5],
                    }
                ]
            }
        }


@pytest.fixture
def engine(monkeypatch) -> FakeEngine:
    fake = FakeEngine()
    monkeypatch.setattr(sdk_module, "get_ocr_engine", lambda: fake)
    return fake


def test_ocr_image_passes_device(engine) -> None:
    result = EmuLens().ocr_image("a.png", device={"serial": "x"})

    assert result["ocr"]["items"][0]["text"] == "开始游戏"
    assert engine.calls == [("a.png", {"serial": "x"}, None)]


def test_ocr_device_captures_then_recognizes(engine, monkeypatch, tmp_path: Path) -> None:
    captured: dict = {}

    def fake_capture(serial, output):
        captured["serial"] = serial
        captured["output"] = Path(output)
        return Path(output)

    monkeypatch.setattr(sdk_module, "capture_screenshot", fake_capture)

    EmuLens().ocr_device("192.168.1.2:5555", output_dir=tmp_path)

    assert captured["serial"] == "192.168.1.2:5555"
    assert captured["output"] == tmp_path / "192.168.1.2_5555.png"
    assert engine.calls[0][1] == {"serial": "192.168.1.2:5555"}


def test_tap_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_tap",
        lambda serial, x, y: {"serial": serial, "x": x, "y": y},
    )

    assert EmuLens().tap("emulator-5554", 3, 4) == {
        "serial": "emulator-5554",
        "x": 3,
        "y": 4,
    }


def test_tap_text_uses_output_dir(monkeypatch, tmp_path: Path) -> None:
    captured: dict = {}

    def fake_tap_text(serial, keyword, **kwargs):
        captured.update(serial=serial, keyword=keyword, **kwargs)
        return {"status": "success"}

    monkeypatch.setattr(sdk_module, "adb_tap_text", fake_tap_text)

    EmuLens(output_dir=tmp_path).tap_text("emulator-5554", "确定")

    assert captured == {
        "serial": "emulator-5554",
        "keyword": "确定",
        "output_dir": tmp_path,
    }


def test_run_flow_uses_output_dir(monkeypatch, tmp_path: Path) -> None:
    captured: dict = {}

    def fake_run_flow(path, **kwargs):
        captured.update(path=path, **kwargs)
        return {"status": "success"}

    monkeypatch.setattr(sdk_module, "run_flow_file", fake_run_flow)

    EmuLens(output_dir=tmp_path).run_flow("flows/a.yaml", serial="s")

    assert captured["path"] == "flows/a.yaml"
    assert captured["serial"] == "s"
    assert captured["output_dir"] == tmp_path / "flows"


def test_find_text_coordinates(engine) -> None:
    client = EmuLens()

    assert client.find_text_coordinates("a.png", "游戏") == [[5, 5]]
    assert client.find_text_coordinates("a.png", "不存在") == []


def test_submit_batch_uses_scheduler(monkeypatch) -> None:
    scheduler = object()
    captured: dict = {}

    monkeypatch.setattr(sdk_module, "get_scheduler", lambda: scheduler)

    def fake_submit_batch(
        target, serials, *, output_dir="output/captures", region=None
    ):
        captured.update(
            scheduler=target,
            serials=serials,
            output_dir=str(output_dir),
            region=region,
        )
        return ["t1", "t2"]

    monkeypatch.setattr(sdk_module, "submit_batch_tasks", fake_submit_batch)

    assert EmuLens().submit_batch(["a", "b"]) == ["t1", "t2"]
    assert captured["scheduler"] is scheduler
    assert captured["serials"] == ["a", "b"]

def test_swipe_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_swipe",
        lambda serial, x1, y1, x2, y2, **kwargs: {
            "serial": serial,
            "from": [x1, y1],
            "to": [x2, y2],
            "duration_ms": kwargs.get("duration_ms", 300),
        },
    )

    result = EmuLens().swipe("emulator-5554", 1, 2, 3, 4, duration_ms=500)

    assert result["to"] == [3, 4]
    assert result["duration_ms"] == 500


def test_type_text_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_type_text",
        lambda serial, text: {"serial": serial, "text": text},
    )

    assert EmuLens().type_text("emulator-5554", "hello")["text"] == "hello"


def test_keyevent_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_keyevent",
        lambda serial, key: {"serial": serial, "key": key},
    )

    assert EmuLens().keyevent("emulator-5554", "back")["key"] == "back"


class _RegionEngine(FakeEngine):
    pass


def test_find_text_passes_region(engine) -> None:
    EmuLens().find_text("a.png", "游戏", region=[0, 0, 100, 50])

    assert engine.calls == [("a.png", None, (0, 0, 100, 50))]


def test_find_text_coordinates_passes_region(engine) -> None:
    EmuLens().find_text_coordinates("a.png", "游戏", region=[1, 2, 30, 40])

    assert engine.calls == [("a.png", None, (1, 2, 30, 40))]


def test_clear_text_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_clear_text",
        lambda serial, count=32: {"serial": serial, "count": count},
    )

    assert EmuLens().clear_text("emulator-5554", 5)["count"] == 5


def test_launch_app_delegates(monkeypatch) -> None:
    monkeypatch.setattr(
        sdk_module,
        "adb_launch_app",
        lambda serial, package: {"serial": serial, "package": package},
    )

    assert EmuLens().launch_app("emulator-5554", "com.example.app")["package"] == (
        "com.example.app"
    )


def test_ocr_device_passes_region(engine, monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        sdk_module, "capture_screenshot", lambda serial, output: Path(output)
    )

    EmuLens().ocr_device(
        "192.168.1.2:5555", output_dir=tmp_path, region=[0, 0, 10, 10]
    )

    assert engine.calls[0][2] == (0, 0, 10, 10)


def test_submit_batch_passes_region(monkeypatch) -> None:
    captured: dict = {}

    monkeypatch.setattr(sdk_module, "get_scheduler", lambda: object())

    def fake_submit_batch(scheduler, serials, *, output_dir="output/captures", region=None):
        captured.update(region=region)
        return ["t1"]

    monkeypatch.setattr(sdk_module, "submit_batch_tasks", fake_submit_batch)

    EmuLens().submit_batch(["a"], region=[0, 0, 10, 10])

    assert captured["region"] == (0, 0, 10, 10)


def test_default_output_dir_honors_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    captured: dict = {}

    def fake_capture(serial, output):
        captured["target"] = Path(output)
        return Path(output)

    monkeypatch.setattr(sdk_module, "capture_screenshot", fake_capture)
    monkeypatch.setattr(
        sdk_module, "get_ocr_engine", lambda: type("E", (), {"predict": lambda *a, **k: {}})()
    )

    EmuLens().ocr_device("192.168.1.2:5555")

    assert captured["target"].parent == tmp_path / "out"
