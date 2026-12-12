from __future__ import annotations

import pytest

from emulens.config import Settings, load_settings


def test_defaults() -> None:
    assert load_settings({}) == Settings(ocr_provider="paddleocr", max_image_size=1920)


def test_env_overrides() -> None:
    settings = load_settings(
        {
            "EMULENS_OCR_PROVIDER": "custom",
            "EMULENS_MAX_IMAGE_SIZE": "640",
        }
    )

    assert settings == Settings(ocr_provider="custom", max_image_size=640)


def test_zero_disables_downscaling() -> None:
    assert load_settings({"EMULENS_MAX_IMAGE_SIZE": "0"}).max_image_size == 0


def test_blank_provider_falls_back_to_default() -> None:
    assert load_settings({"EMULENS_OCR_PROVIDER": "  "}).ocr_provider == "paddleocr"


@pytest.mark.parametrize("value", ["abc", "-1"])
def test_invalid_max_image_size_raises(value: str) -> None:
    with pytest.raises(ValueError):
        load_settings({"EMULENS_MAX_IMAGE_SIZE": value})

def test_output_dir_defaults_to_relative_output(monkeypatch) -> None:
    from pathlib import Path

    from emulens.config import output_dir

    monkeypatch.delenv("EMULENS_OUTPUT_DIR", raising=False)

    assert output_dir() == Path("output")


def test_output_dir_honors_env(monkeypatch, tmp_path) -> None:
    from emulens.config import output_dir

    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))

    assert output_dir() == tmp_path / "out"
