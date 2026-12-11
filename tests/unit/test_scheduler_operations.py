from __future__ import annotations

from pathlib import Path

import pytest

import emulens.scheduler.operations as operations
from emulens.scheduler import TaskScheduler


class FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict | None]] = []

    def predict(self, image, device=None) -> dict:
        self.calls.append((str(image), device))
        return {"image": str(image), "device": device}


@pytest.fixture
def engine(monkeypatch) -> FakeEngine:
    fake = FakeEngine()
    monkeypatch.setattr(operations, "get_ocr_engine", lambda: fake)
    return fake


@pytest.fixture
def scheduler():
    instance = TaskScheduler()
    yield instance
    instance.shutdown()


def test_submit_ocr_runs_predict(engine, scheduler) -> None:
    task = scheduler.wait(
        operations.submit_ocr(scheduler, "a.png", device={"serial": "x"}), timeout=2
    )

    assert task["status"] == "success"
    assert engine.calls == [("a.png", {"serial": "x"})]
    assert task["result"]["task_id"] == task["task_id"]


def test_submit_device_ocr_captures_then_recognizes(
    engine, scheduler, monkeypatch, tmp_path: Path
) -> None:
    calls = []

    def fake_capture(serial, target):
        calls.append((serial, Path(target)))
        return Path(target)

    monkeypatch.setattr(operations, "capture_screenshot", fake_capture)

    task = scheduler.wait(
        operations.submit_device_ocr(scheduler, "192.168.1.2:5555", output_dir=tmp_path),
        timeout=2,
    )

    assert task["status"] == "success"
    assert calls == [("192.168.1.2:5555", tmp_path / "192.168.1.2_5555.png")]
    assert engine.calls[0][1] == {"serial": "192.168.1.2:5555"}


def test_submit_batch_returns_one_id_per_device(
    engine, scheduler, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        operations, "capture_screenshot", lambda serial, target: Path(target)
    )

    task_ids = operations.submit_batch(scheduler, ["a", "b"], output_dir=tmp_path)
    for task_id in task_ids:
        scheduler.wait(task_id, timeout=2)

    assert len(task_ids) == 2
    assert len(engine.calls) == 2