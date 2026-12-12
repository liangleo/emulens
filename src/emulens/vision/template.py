"""Grayscale template matching over screenshots (OpenCV)."""

from __future__ import annotations

import math
from pathlib import Path

import cv2

from emulens.image_processor import load_image


def validate_threshold(threshold: float) -> None:
    """Reject thresholds outside (0, 1]; NaN fails the comparison."""
    if not 0 < threshold <= 1:
        raise ValueError(f"阈值必须在 0 到 1 之间：{threshold}")


def match_template(
    image_path: str | Path,
    template_path: str | Path,
    threshold: float = 0.8,
) -> dict | None:
    """Return the best match above threshold, or None when nothing fits."""
    validate_threshold(threshold)
    image = cv2.cvtColor(load_image(image_path), cv2.COLOR_BGR2GRAY)
    template = cv2.cvtColor(load_image(template_path), cv2.COLOR_BGR2GRAY)
    height, width = template.shape[:2]
    image_height, image_width = image.shape[:2]
    if width > image_width or height > image_height:
        raise ValueError(f"模板尺寸 {width}x{height} 大于截图 {image_width}x{image_height}")
    if float(template.std()) < 1e-6:
        raise ValueError("模板图没有可区分的内容（纯色）")

    result = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    score = float(max_val)
    if not math.isfinite(score) or score < threshold:
        return None

    x, y = max_loc
    return {
        "confidence": round(score, 4),
        "bbox": [int(x), int(y), int(width), int(height)],
        "center": [int(x + width // 2), int(y + height // 2)],
    }