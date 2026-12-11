"""Screen fingerprinting and OCR cache for flow steps."""

from __future__ import annotations

from pathlib import Path

import cv2

STATUS_BAR_RATIO = 0.04
BAND_RANGE = (0.55, 1.0)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _dhash(gray, y0: float = 0.0, y1: float = 1.0) -> int:
    top = int(gray.shape[0] * STATUS_BAR_RATIO)
    region = gray[top:, :]
    height = region.shape[0]
    if y0 > 0.0 or y1 < 1.0:
        region = region[int(height * y0) : int(height * y1), :]
    resized = cv2.resize(region, (9, 8))
    bits = 0
    for value in (resized[:, 1:] > resized[:, :-1]).flatten():
        bits = (bits << 1) | int(value)
    return bits


def fingerprint(image: str | Path) -> tuple[int, int, int, int]:
    """Return (full_hash, band_hash, width, height) for a screenshot."""
    path = Path(image)
    gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError(f"无法读取截图：{path}")
    height, width = gray.shape[:2]
    return (_dhash(gray), _dhash(gray, *BAND_RANGE), width, height)