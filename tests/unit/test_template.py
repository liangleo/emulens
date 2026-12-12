from __future__ import annotations

import cv2
import numpy as np
import pytest

from emulens.vision.template import match_template, validate_threshold


def _noise(path, width=300, height=200, seed=0):
    image = np.random.default_rng(seed).integers(0, 256, (height, width, 3), dtype=np.uint8)
    cv2.imwrite(str(path), image)
    return image


def test_match_finds_known_patch(tmp_path) -> None:
    image = _noise(tmp_path / "screen.png")
    template = image[60:110, 120:180].copy()
    cv2.imwrite(str(tmp_path / "t.png"), template)

    match = match_template(tmp_path / "screen.png", tmp_path / "t.png")

    assert match == {"confidence": 1.0, "bbox": [120, 60, 60, 50], "center": [150, 85]}


def test_returns_none_below_threshold(tmp_path) -> None:
    _noise(tmp_path / "screen.png", seed=1)
    _noise(tmp_path / "t.png", width=60, height=50, seed=2)

    assert match_template(tmp_path / "screen.png", tmp_path / "t.png", 0.99) is None


def test_rejects_template_larger_than_image(tmp_path) -> None:
    _noise(tmp_path / "screen.png", width=100, height=80)
    _noise(tmp_path / "t.png", width=200, height=100)

    with pytest.raises(ValueError, match="大于截图"):
        match_template(tmp_path / "screen.png", tmp_path / "t.png")


def test_rejects_flat_template(tmp_path) -> None:
    _noise(tmp_path / "screen.png")
    cv2.imwrite(str(tmp_path / "t.png"), np.full((40, 40, 3), 128, dtype=np.uint8))

    with pytest.raises(ValueError, match="纯色"):
        match_template(tmp_path / "screen.png", tmp_path / "t.png")


def test_flat_screenshot_is_no_match(tmp_path) -> None:
    cv2.imwrite(str(tmp_path / "screen.png"), np.full((200, 300, 3), 128, np.uint8))
    _noise(tmp_path / "t.png", width=40, height=40, seed=3)

    assert match_template(tmp_path / "screen.png", tmp_path / "t.png") is None


@pytest.mark.parametrize("value", [0, -0.1, 1.5, float("nan")])
def test_rejects_bad_threshold(value) -> None:
    with pytest.raises(ValueError, match="阈值"):
        validate_threshold(value)