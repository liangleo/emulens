from __future__ import annotations

from pathlib import Path

import pytest

from emulens.ocr.providers.base import TextItem
from emulens.ocr.providers.paddleocr_provider import PaddleOCRProvider


class FakeArray:
    def __init__(self, values: list[list[int]]) -> None:
        self._values = values

    def tolist(self) -> list[list[int]]:
        return self._values


class FakeResult:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class FakePaddleOCR:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.calls: list[str] = []

    def predict(self, image_path: str) -> list[FakeResult]:
        self.calls.append(image_path)
        return [
            FakeResult(
                {
                    "res": {
                        "rec_texts": ["hello", "world"],
                        "rec_scores": [0.9],
                        "rec_polys": [FakeArray([[0, 0], [1, 0], [1, 1], [0, 1]])],
                    }
                }
            )
        ]


@pytest.fixture
def fake_model(monkeypatch) -> list[FakePaddleOCR]:
    created: list[FakePaddleOCR] = []

    def factory(**kwargs) -> FakePaddleOCR:
        instance = FakePaddleOCR(**kwargs)
        created.append(instance)
        return instance

    monkeypatch.setattr(
        "emulens.ocr.providers.paddleocr_provider.PaddleOCR", factory
    )
    return created


def test_initialize_uses_lazy_model_and_standard_flags(fake_model) -> None:
    provider = PaddleOCRProvider()

    assert not provider.initialized
    provider.initialize()

    assert provider.initialized
    assert fake_model[0].kwargs == {
        "lang": "ch",
        "device": "cpu",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    }


def test_initialize_passes_model_dirs_from_env(fake_model, monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PADDLE_OCR_DET_MODEL_DIR", str(tmp_path / "det"))
    monkeypatch.setenv("PADDLE_OCR_REC_MODEL_DIR", str(tmp_path / "rec"))

    PaddleOCRProvider().initialize()

    assert fake_model[0].kwargs["text_detection_model_dir"] == str(tmp_path / "det")
    assert fake_model[0].kwargs["text_recognition_model_dir"] == str(tmp_path / "rec")


def test_recognize_normalizes_3x_result(fake_model, tmp_path: Path) -> None:
    items = PaddleOCRProvider().recognize(tmp_path / "screen.png")

    assert items == [
        TextItem("hello", 0.9, [[0, 0], [1, 0], [1, 1], [0, 1]]),
        TextItem("world", None, None),
    ]


def test_recognize_reuses_single_model_instance(fake_model, tmp_path: Path) -> None:
    provider = PaddleOCRProvider()

    provider.recognize(tmp_path / "a.png")
    provider.recognize(tmp_path / "b.png")

    assert len(fake_model) == 1
    assert fake_model[0].calls == [str(tmp_path / "a.png"), str(tmp_path / "b.png")]

def test_create_provider_returns_paddleocr() -> None:
    from emulens.ocr.providers import create_provider

    assert isinstance(create_provider("paddleocr"), PaddleOCRProvider)


def test_create_provider_rejects_unknown_name() -> None:
    from emulens.ocr.providers import create_provider

    with pytest.raises(ValueError, match="paddleocr"):
        create_provider("nope")


def test_initialize_passes_model_names_from_env(fake_model, monkeypatch) -> None:
    monkeypatch.setenv("PADDLE_OCR_DET_MODEL_NAME", "PP-OCRv6_small_det")
    monkeypatch.setenv("PADDLE_OCR_REC_MODEL_NAME", "PP-OCRv6_small_rec")

    PaddleOCRProvider().initialize()

    assert fake_model[0].kwargs["text_detection_model_name"] == "PP-OCRv6_small_det"
    assert fake_model[0].kwargs["text_recognition_model_name"] == "PP-OCRv6_small_rec"
