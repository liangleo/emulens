from __future__ import annotations

from pathlib import Path

import pytest

import emulens.sdk as sdk_module
from emulens.sdk import EmuLens


class FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict | None]] = []

    def predict(self, image, device=None) -> dict:
        self.calls.append((str(image), device))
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
    assert engine.calls == [("a.png", {"serial": "x"})]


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


def test_find_text_coordinates(engine) -> None:
    client = EmuLens()

    assert client.find_text_coordinates("a.png", "游戏") == [[5, 5]]
    assert client.find_text_coordinates("a.png", "不存在") == []


def test_submit_batch_uses_scheduler(monkeypatch) -> None:
    scheduler = object()
    captured: dict = {}

    monkeypatch.setattr(sdk_module, "get_scheduler", lambda: scheduler)

    def fake_submit_batch(target, serials, *, output_dir="output/captures"):
        captured.update(scheduler=target, serials=serials, output_dir=str(output_dir))
        return ["t1", "t2"]

    monkeypatch.setattr(sdk_module, "submit_batch_tasks", fake_submit_batch)

    assert EmuLens().submit_batch(["a", "b"]) == ["t1", "t2"]
    assert captured["scheduler"] is scheduler
    assert captured["serials"] == ["a", "b"]