"""Screen fingerprinting and OCR cache for flow steps."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2

STATUS_BAR_RATIO = 0.04
BAND_RANGE = (0.55, 1.0)


@dataclass(frozen=True)
class ScreenReference:
    name: str
    path: Path
    width: int
    height: int
    full_hash: int
    band_hash: int
    image_sha256: str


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


def load_references(directory: Path) -> list[ScreenReference]:
    references = []
    for path in sorted(directory.glob("*.png")):
        full_hash, band_hash, width, height = fingerprint(path)
        references.append(
            ScreenReference(
                name=path.stem,
                path=path,
                width=width,
                height=height,
                full_hash=full_hash,
                band_hash=band_hash,
                image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
    return references


def find_match(
    references: Sequence[ScreenReference],
    full_hash: int,
    band_hash: int,
    width: int,
    height: int,
    *,
    match_distance: int = 20,
    band_distance: int = 12,
) -> ScreenReference | None:
    candidates = []
    for reference in references:
        if (reference.width, reference.height) != (width, height):
            continue
        full_distance = hamming(reference.full_hash, full_hash)
        band_distance_value = hamming(reference.band_hash, band_hash)
        if (
            full_distance <= match_distance
            and band_distance_value <= band_distance
        ):
            candidates.append((full_distance, reference.name, reference))
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item[0], item[1]))[2]