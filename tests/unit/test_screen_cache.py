from __future__ import annotations

import hashlib
import json
import logging
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from emulens.flows.screen_cache import (
    ScreenCache,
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
        for x in range(0, 720, 160):
            cv2.rectangle(image, (x, 900), (x + 80, 1280), (0, 0, 0), -1)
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
    name: str,
    full: int = 0,
    band: int = 0,
    width: int = 720,
    height: int = 1280,
    sample: bytes = b"",
) -> ScreenReference:
    return ScreenReference(
        name=name,
        path=Path(f"{name}.png"),
        width=width,
        height=height,
        full_hash=full,
        band_hash=band,
        image_sha256="x",
        sample=sample,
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


def _items() -> list[dict]:
    return [
        {"text": "任务", "confidence": 0.99, "bbox": None, "center": [10, 10]},
        {"text": "商城", "confidence": 0.99, "bbox": None, "center": [500, 1200]},
    ]


def _cache_setup(tmp_path: Path):
    screens = tmp_path / "screens"
    screens.mkdir()
    _scene(screens / "main.png")
    live = tmp_path / "live.png"
    shutil.copy(screens / "main.png", live)
    cache = ScreenCache.from_config({"dir": "screens"}, tmp_path)
    assert cache is not None
    return cache, screens, live


def test_lookup_lazily_ocrs_reference_and_reuses_sidecar(tmp_path: Path) -> None:
    cache, screens, live = _cache_setup(tmp_path)
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    first, hit = cache.lookup(live, ocr_items=fake_ocr)
    second, hit_again = cache.lookup(live, ocr_items=fake_ocr)

    assert (hit, hit_again) == ("main", "main")
    assert first == second == _items()
    assert len(calls) == 1
    assert (screens / "main.json").is_file()
    assert cache.summary() == {"hits": 2, "misses": 0, "references": 1}


def test_lookup_filters_items_by_region(tmp_path: Path) -> None:
    cache, _, live = _cache_setup(tmp_path)

    items, hit = cache.lookup(
        live, ocr_items=lambda path: _items(), region=(0, 0, 100, 100)
    )

    assert hit == "main"
    assert [item["text"] for item in items] == ["任务"]


def test_lookup_misses_on_unknown_screen(tmp_path: Path) -> None:
    cache, _, _ = _cache_setup(tmp_path)
    other = tmp_path / "other.png"
    _scene(other, bottom_change=True)

    items, hit = cache.lookup(other, ocr_items=lambda path: _items())

    assert (items, hit) == (None, None)
    assert cache.summary()["misses"] == 1


def test_lookup_recovers_from_corrupt_sidecar(tmp_path: Path) -> None:
    cache, screens, live = _cache_setup(tmp_path)
    (screens / "main.json").write_text("not json", encoding="utf-8")
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    items, hit = cache.lookup(live, ocr_items=fake_ocr)

    assert hit == "main" and items == _items()
    assert len(calls) == 1
    assert json.loads((screens / "main.json").read_text(encoding="utf-8"))["items"]


def test_lookup_treats_ocr_failure_as_miss(tmp_path: Path) -> None:
    cache, _, live = _cache_setup(tmp_path)

    def fail(path: Path) -> list[dict]:
        raise RuntimeError("ocr down")

    assert cache.lookup(live, ocr_items=fail) == (None, None)
    assert cache.summary()["misses"] == 1


def test_lookup_reocrs_when_reference_image_changed(tmp_path: Path) -> None:
    _, screens, live = _cache_setup(tmp_path)
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    ScreenCache.from_config({"dir": "screens"}, tmp_path).lookup(
        live, ocr_items=fake_ocr
    )
    _scene(screens / "main.png", bottom_change=True)
    shutil.copy(screens / "main.png", live)

    cache = ScreenCache.from_config({"dir": "screens"}, tmp_path)
    _, hit = cache.lookup(live, ocr_items=fake_ocr)

    assert hit == "main"
    assert len(calls) == 2


def test_from_config_returns_none_without_directory(tmp_path: Path) -> None:
    assert ScreenCache.from_config(None, tmp_path) is None
    assert ScreenCache.from_config({"dir": "missing"}, tmp_path) is None


def test_from_config_rejects_bad_thresholds(tmp_path: Path) -> None:
    (tmp_path / "screens").mkdir()

    with pytest.raises(ValueError, match="match_distance"):
        ScreenCache.from_config({"match_distance": 65}, tmp_path)
    with pytest.raises(ValueError, match="band_distance"):
        ScreenCache.from_config({"band_distance": -1}, tmp_path)


def test_load_references_skips_corrupt_png(tmp_path: Path) -> None:
    _scene(tmp_path / "good.png")
    (tmp_path / "bad.png").write_bytes(b"not a png")

    refs = load_references(tmp_path)

    assert [ref.name for ref in refs] == ["good"]


def test_lookup_rejects_malformed_sidecar_items(tmp_path: Path) -> None:
    cache, screens, live = _cache_setup(tmp_path)
    payload = {
        "schema_version": 1,
        "image_sha256": hashlib.sha256((screens / "main.png").read_bytes()).hexdigest(),
        "width": 720,
        "height": 1280,
        "items": [1],
    }
    (screens / "main.json").write_text(json.dumps(payload), encoding="utf-8")
    calls: list[Path] = []

    def fake_ocr(path: Path) -> list[dict]:
        calls.append(Path(path))
        return _items()

    items, hit = cache.lookup(live, ocr_items=fake_ocr)

    assert hit == "main"
    assert items == _items()
    assert len(calls) == 1


def test_match_rejects_large_pixel_change() -> None:
    ref = _ref("main", sample=bytes([255]) * (64 * 64))

    assert find_match([ref], 0, 0, 720, 1280, sample=bytes([0]) * (64 * 64)) is None


def test_match_accepts_similar_pixels() -> None:
    sample = bytes([128]) * (64 * 64)
    ref = _ref("main", sample=sample)

    assert find_match([ref], 0, 0, 720, 1280, sample=sample) is ref


def test_lookup_misses_when_popup_covers_main(tmp_path: Path) -> None:
    cache, _, live = _cache_setup(tmp_path)
    image = cv2.imread(str(live))
    cv2.rectangle(image, (60, 260), (660, 900), (20, 20, 40), -1)
    for y in range(320, 860, 90):
        cv2.rectangle(image, (120, y), (600, y + 40), (200, 200, 200), -1)
    cv2.imwrite(str(live), image)

    assert cache.lookup(live, ocr_items=lambda path: _items()) == (None, None)


def test_lookup_logs_nearest_distances_on_miss(tmp_path: Path, caplog) -> None:
    cache, _, _ = _cache_setup(tmp_path)
    other = tmp_path / "other.png"
    _scene(other, bottom_change=True)

    with caplog.at_level(logging.DEBUG, logger="emulens.flows"):
        cache.lookup(other, ocr_items=lambda path: _items())

    assert "screen cache miss" in caplog.text
    assert "nearest=main" in caplog.text
    assert "full=" in caplog.text and "band=" in caplog.text
