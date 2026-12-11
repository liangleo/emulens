from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from emulens.flows.screen_cache import (
    ScreenReference,
    find_match,
    fingerprint,
    hamming,
    load_references,
)


def _scene(path: Path, bottom_change: bool = False) -> Path:
    image = np.full((1280, 720, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 200), (650, 400), (0, 0, 0), -1)
    cv2.rectangle(image, (0, 760), (720, 780), (0, 0, 0), -1)
    if bottom_change:
        cv2.rectangle(image, (10, 1000), (50, 1040), (0, 0, 0), -1)
    cv2.imwrite(str(path), image)
    return path


def test_fingerprint_ignores_status_bar(tmp_path: Path) -> None:
    first = _scene(tmp_path / "a.png")
    second = _scene(tmp_path / "b.png")
    image = cv2.imread(str(second))
    image[0:40, :] = 0
    cv2.imwrite(str(second), image)

    assert fingerprint(first)[:2] == fingerprint(second)[:2]


def test_fingerprint_detects_bottom_change(tmp_path: Path) -> None:
    base = fingerprint(_scene(tmp_path / "a.png"))
    changed = fingerprint(_scene(tmp_path / "b.png", bottom_change=True))

    assert base[0:2] != changed[0:2]
    assert hamming(base[1], changed[1]) > 0


def test_fingerprint_returns_image_size(tmp_path: Path) -> None:
    _, _, width, height = fingerprint(_scene(tmp_path / "a.png"))

    assert (width, height) == (720, 1280)


def test_hamming_counts_differing_bits() -> None:
    assert hamming(0b1010, 0b0011) == 2

def _ref(
    name: str, full: int = 0, band: int = 0, width: int = 720, height: int = 1280
) -> ScreenReference:
    return ScreenReference(
        name=name,
        path=Path(f"{name}.png"),
        width=width,
        height=height,
        full_hash=full,
        band_hash=band,
        image_sha256="x",
    )


def test_match_requires_both_thresholds() -> None:
    ref = _ref("main")

    assert find_match([ref], 0b111, 0b0, 720, 1280) is ref
    assert find_match([ref], (1 << 21) - 1, 0, 720, 1280) is None
    assert find_match([ref], 0, (1 << 13) - 1, 720, 1280) is None


def test_match_requires_same_size() -> None:
    ref = _ref("main")

    assert find_match([ref], 0, 0, 1080, 1920) is None


def test_match_picks_nearest_full_hash() -> None:
    far = _ref("far", full=0b1111)
    near = _ref("near", full=0b1)

    assert find_match([far, near], 0, 0, 720, 1280) is near


def test_load_references_ignores_non_png(tmp_path: Path) -> None:
    _scene(tmp_path / "main.png")
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")

    refs = load_references(tmp_path)

    assert [ref.name for ref in refs] == ["main"]
