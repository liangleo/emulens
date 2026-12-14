from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from emulens.ocr.engine import OCREngine
from emulens.ocr.providers.base import TextItem


class FakeProvider:
    name = "fake"

    def __init__(self, items: list[TextItem] | None = None) -> None:
        self._items = items or [
            TextItem("hello", 0.9, [[0, 0], [10, 0], [10, 10], [0, 10]]),
            TextItem("world", 0.5, [[20, 20], [30, 20], [30, 30], [20, 30]]),
        ]
        self.initialized = False
        self.paths: list[Path] = []
        self.shapes: list[tuple[int, ...] | None] = []

    def initialize(self) -> None:
        time.sleep(0.005)
        self.initialized = True

    def recognize(self, image_path: Path) -> list[TextItem]:
        self.paths.append(Path(image_path))
        image = cv2.imread(str(image_path))
        self.shapes.append(None if image is None else image.shape)
        return list(self._items)


def _write_image(path: Path, width: int, height: int) -> Path:
    image = np.zeros((height, width, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), image)
    return path


@pytest.fixture
def image(tmp_path: Path) -> Path:
    return _write_image(tmp_path / "screen.png", 40, 20)


def test_predict_returns_roadmap_schema(image: Path) -> None:
    result = OCREngine(FakeProvider()).predict(image)

    assert set(result) == {
        "schema_version",
        "task_id",
        "device",
        "image",
        "ocr",
        "status",
        "created_at",
    }
    assert result["schema_version"] == "1.0"
    assert result["status"] == "success"
    assert result["task_id"].startswith("task-")
    assert result["device"] is None
    assert result["image"] == {"width": 40, "height": 20, "path": str(image.resolve())}
    assert result["created_at"]

    ocr = result["ocr"]
    assert ocr["engine"] == "fake"
    assert ocr["text_count"] == 2
    assert ocr["duration_ms"] >= 0
    assert ocr["init_duration_ms"] >= 0
    assert ocr["items"][0] == {
        "text": "hello",
        "confidence": 0.9,
        "bbox": [[0, 0], [10, 0], [10, 10], [0, 10]],
        "center": [5, 5],
    }
    assert ocr["items"][1]["center"] == [25, 25]


def test_predict_respects_task_id_and_device(image: Path) -> None:
    result = OCREngine(FakeProvider()).predict(
        image, task_id="task-123", device={"serial": "emulator-5554"}
    )

    assert result["task_id"] == "task-123"
    assert result["device"] == {"serial": "emulator-5554"}


def test_predict_filters_low_confidence(image: Path) -> None:
    result = OCREngine(FakeProvider()).predict(image, min_confidence=0.8)

    assert [item["text"] for item in result["ocr"]["items"]] == ["hello"]
    assert result["ocr"]["text_count"] == 1


def test_init_duration_only_reported_on_first_predict(image: Path) -> None:
    engine = OCREngine(FakeProvider())

    first = engine.predict(image)
    second = engine.predict(image)

    assert first["ocr"]["init_duration_ms"] > 0
    assert second["ocr"]["init_duration_ms"] == 0.0


def test_large_image_is_downscaled_and_boxes_scaled_back(tmp_path: Path) -> None:
    image = _write_image(tmp_path / "big.png", 3000, 2000)
    item = TextItem("big", 0.99, [[96, 64], [192, 64], [192, 128], [96, 128]])
    provider = FakeProvider([item])

    result = OCREngine(provider).predict(image)

    assert result["image"]["width"] == 3000
    assert result["image"]["height"] == 2000
    work_path = provider.paths[0]
    assert work_path != image
    assert not work_path.exists(), "临时降采样文件应已清理"
    assert result["ocr"]["items"][0]["bbox"] == [
        [150, 100], [300, 100], [300, 200], [150, 200]
    ]
    assert result["ocr"]["items"][0]["center"] == [225, 150]


def test_missing_image_raises_before_provider(tmp_path: Path) -> None:
    provider = FakeProvider()

    with pytest.raises(FileNotFoundError):
        OCREngine(provider).predict(tmp_path / "nope.png")

    assert provider.paths == []

def test_region_ocr_crops_and_offsets_coordinates(tmp_path: Path) -> None:
    image = _write_image(tmp_path / "screen.png", 100, 80)
    item = TextItem("hit", 0.9, [[0, 0], [10, 0], [10, 10], [0, 10]])
    provider = FakeProvider([item])

    result = OCREngine(provider).predict(image, region=(20, 10, 50, 40))

    assert provider.shapes[0] == (40, 50, 3)
    assert not provider.paths[0].exists()
    assert result["image"]["width"] == 100
    assert result["ocr"]["items"][0]["bbox"] == [
        [20, 10], [30, 10], [30, 20], [20, 20]
    ]
    assert result["ocr"]["items"][0]["center"] == [25, 15]


@pytest.mark.parametrize("region", [(90, 70, 20, 20), (0, 0, 0, 10), (-1, 0, 10, 10)])
def test_invalid_region_raises(tmp_path: Path, region) -> None:
    image = _write_image(tmp_path / "screen.png", 100, 80)

    with pytest.raises(ValueError):
        OCREngine(FakeProvider()).predict(image, region=region)


def test_custom_max_size_downscales(tmp_path: Path) -> None:
    image = _write_image(tmp_path / "screen.png", 200, 100)
    item = TextItem("x", 0.9, [[0, 0], [10, 0], [10, 10], [0, 10]])
    provider = FakeProvider([item])

    result = OCREngine(provider, max_image_size=100).predict(image)

    assert provider.shapes[0] == (50, 100, 3)
    assert result["ocr"]["items"][0]["bbox"] == [[0, 0], [20, 0], [20, 20], [0, 20]]


def test_zero_max_size_disables_downscaling(tmp_path: Path) -> None:
    image = _write_image(tmp_path / "screen.png", 200, 100)
    provider = FakeProvider()

    OCREngine(provider, max_image_size=0).predict(image)

    assert provider.paths[0] == image


def test_unknown_provider_from_env_raises(monkeypatch) -> None:
    monkeypatch.setenv("EMULENS_OCR_PROVIDER", "nope")

    with pytest.raises(ValueError, match="未知 OCR Provider"):
        OCREngine()


def test_predict_serializes_provider_calls(image: Path) -> None:
    active = 0
    peak = 0
    guard = threading.Lock()

    class SlowProvider(FakeProvider):
        name = "slow"

        def __init__(self) -> None:
            super().__init__(items=[])
            self.initialized = True

        def initialize(self) -> None:
            pass

        def recognize(self, image_path: Path) -> list[TextItem]:
            nonlocal active, peak
            with guard:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with guard:
                active -= 1
            return []

    engine = OCREngine(SlowProvider())
    threads = [threading.Thread(target=engine.predict, args=(image,)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert peak == 1
