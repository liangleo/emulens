"""Screen fingerprinting and OCR cache for flow steps."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger("emulens.flows")

STATUS_BAR_RATIO = 0.04
BAND_RANGE = (0.55, 1.0)
SAMPLE_SIZE = 64
MAD_DISTANCE = 20.0
BLOCK_DIFF_THRESHOLD = 20
BLOCK_DIFF_RATIO = 0.35


@dataclass(frozen=True)
class ScreenReference:
    name: str
    path: Path
    width: int
    height: int
    full_hash: int
    band_hash: int
    image_sha256: str
    sample: bytes = b""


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


def sample_image(image: str | Path) -> bytes:
    """Return a 64x64 grayscale sample used for the pixel-difference check."""
    path = Path(image)
    gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError(f"无法读取截图：{path}")
    return cv2.resize(gray, (SAMPLE_SIZE, SAMPLE_SIZE)).tobytes()


def _pixel_metrics(live: bytes, reference: bytes) -> tuple[float, float]:
    left = np.frombuffer(live, dtype=np.uint8).astype(np.int16)
    right = np.frombuffer(reference, dtype=np.uint8).astype(np.int16)
    diff = np.abs(left - right)
    blocks = diff.reshape(16, 4, 16, 4).mean(axis=(1, 3))
    return float(diff.mean()), float((blocks > BLOCK_DIFF_THRESHOLD).mean())


def load_references(directory: Path) -> list[ScreenReference]:
    references = []
    for path in sorted(directory.glob("*.png")):
        try:
            full_hash, band_hash, width, height = fingerprint(path)
            sample = sample_image(path)
            image_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        except (OSError, ValueError):
            continue
        references.append(
            ScreenReference(
                name=path.stem,
                path=path,
                width=width,
                height=height,
                full_hash=full_hash,
                band_hash=band_hash,
                image_sha256=image_sha256,
                sample=sample,
            )
        )
    return references


def _candidate_metrics(
    reference: ScreenReference,
    full_hash: int,
    band_hash: int,
    sample: bytes | None,
) -> tuple[int, int, float | None, float | None]:
    full_distance = hamming(reference.full_hash, full_hash)
    band_distance_value = hamming(reference.band_hash, band_hash)
    mad: float | None = None
    block_ratio: float | None = None
    if sample is not None and reference.sample:
        if len(sample) == len(reference.sample):
            mad, block_ratio = _pixel_metrics(sample, reference.sample)
        else:
            mad, block_ratio = float("inf"), 1.0
    return full_distance, band_distance_value, mad, block_ratio


def find_match_with_details(
    references: Sequence[ScreenReference],
    full_hash: int,
    band_hash: int,
    width: int,
    height: int,
    *,
    match_distance: int = 20,
    band_distance: int = 12,
    sample: bytes | None = None,
) -> tuple[ScreenReference | None, dict[str, Any] | None]:
    candidates = []
    nearest: tuple[int, str, dict[str, Any]] | None = None
    for reference in references:
        if (reference.width, reference.height) != (width, height):
            continue
        full_distance, band_distance_value, mad, block_ratio = _candidate_metrics(
            reference, full_hash, band_hash, sample
        )
        details = {
            "nearest": reference.name,
            "full_distance": full_distance,
            "band_distance": band_distance_value,
            "mad": mad,
            "block_ratio": block_ratio,
        }
        if nearest is None or (full_distance, reference.name) < (
            nearest[0],
            nearest[1],
        ):
            nearest = (full_distance, reference.name, details)
        if full_distance > match_distance or band_distance_value > band_distance:
            continue
        if mad is not None and (
            mad > MAD_DISTANCE or block_ratio > BLOCK_DIFF_RATIO
        ):
            continue
        candidates.append((full_distance, reference.name, reference))
    match = (
        min(candidates, key=lambda item: (item[0], item[1]))[2]
        if candidates
        else None
    )
    return match, (nearest[2] if nearest else None)


def find_match(
    references: Sequence[ScreenReference],
    full_hash: int,
    band_hash: int,
    width: int,
    height: int,
    *,
    match_distance: int = 20,
    band_distance: int = 12,
    sample: bytes | None = None,
) -> ScreenReference | None:
    match, _ = find_match_with_details(
        references,
        full_hash,
        band_hash,
        width,
        height,
        match_distance=match_distance,
        band_distance=band_distance,
        sample=sample,
    )
    return match


def _threshold(screens: dict[str, Any], key: str, default: int) -> int:
    value = screens.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 64:
        raise ValueError(f"screens.{key} 需要 0..64 的整数")
    return value


def _filter_region(
    items: list[dict],
    region: tuple[int, int, int, int],
) -> list[dict]:
    x, y, width, height = region
    kept = []
    for item in items:
        center = item.get("center")
        if not center or len(center) != 2:
            continue
        center_x, center_y = center
        if x <= center_x < x + width and y <= center_y < y + height:
            kept.append(item)
    return kept


def _valid_items(items: object) -> bool:
    if not isinstance(items, list):
        return False
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            return False
        center = item.get("center")
        if center is not None and (
            not isinstance(center, (list, tuple)) or len(center) != 2
        ):
            return False
    return True


class ScreenCache:
    """Match screenshots to reference images and reuse their OCR results."""

    def __init__(
        self,
        references: list[ScreenReference],
        *,
        match_distance: int = 20,
        band_distance: int = 12,
    ) -> None:
        self.references = references
        self.match_distance = match_distance
        self.band_distance = band_distance
        self.hits = 0
        self.misses = 0

    @classmethod
    def from_config(cls, screens: Any, base_dir: Path) -> ScreenCache | None:
        if screens is None:
            return None
        if not isinstance(screens, dict):
            raise ValueError("screens 必须是映射")
        directory_value = screens.get("dir", "screens")
        if not isinstance(directory_value, str) or not directory_value:
            raise ValueError("screens.dir 必须是非空字符串")
        directory = Path(directory_value)
        if not directory.is_absolute():
            directory = base_dir / directory
        match_distance = _threshold(screens, "match_distance", 20)
        band_distance = _threshold(screens, "band_distance", 12)
        if not directory.is_dir():
            return None
        references = load_references(directory)
        if not references:
            return None
        return cls(
            references,
            match_distance=match_distance,
            band_distance=band_distance,
        )

    def lookup(
        self,
        image: str | Path,
        *,
        ocr_items: Callable[[Path], list[dict]],
        region: tuple[int, int, int, int] | None = None,
    ) -> tuple[list[dict] | None, str | None]:
        full_hash, band_hash, width, height = fingerprint(image)
        reference, nearest = find_match_with_details(
            self.references,
            full_hash,
            band_hash,
            width,
            height,
            match_distance=self.match_distance,
            band_distance=self.band_distance,
            sample=sample_image(image),
        )
        if reference is None:
            self.misses += 1
            if nearest is None:
                logger.debug(
                    "screen cache miss: %sx%s, no same-size reference", width, height
                )
            else:
                logger.debug(
                    "screen cache miss: %sx%s nearest=%s full=%s band=%s "
                    "mad=%s blocks=%s",
                    width,
                    height,
                    nearest["nearest"],
                    nearest["full_distance"],
                    nearest["band_distance"],
                    nearest["mad"],
                    nearest["block_ratio"],
                )
            return None, None

        try:
            items = self._load_items(reference)
            if items is None:
                items = ocr_items(reference.path)
                try:
                    self._save_items(reference, items)
                except OSError:
                    pass
        except Exception:
            self.misses += 1
            return None, None

        self.hits += 1
        if region is not None:
            items = _filter_region(items, region)
        return items, reference.name

    def summary(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "references": len(self.references),
        }

    @staticmethod
    def _load_items(reference: ScreenReference) -> list[dict] | None:
        sidecar = reference.path.with_suffix(".json")
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            return None
        if data.get("image_sha256") != reference.image_sha256:
            return None
        if (data.get("width"), data.get("height")) != (
            reference.width,
            reference.height,
        ):
            return None
        items = data.get("items")
        return items if _valid_items(items) else None

    @staticmethod
    def _save_items(reference: ScreenReference, items: list[dict]) -> None:
        sidecar = reference.path.with_suffix(".json")
        payload = {
            "schema_version": 1,
            "image_sha256": reference.image_sha256,
            "width": reference.width,
            "height": reference.height,
            "items": items,
        }
        temporary = sidecar.with_name(sidecar.name + ".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, sidecar)