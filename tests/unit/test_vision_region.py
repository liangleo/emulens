from __future__ import annotations

import pytest

from emulens.vision.region import normalize_region


def test_normalize_none() -> None:
    assert normalize_region(None) is None


def test_normalize_list_and_tuple() -> None:
    assert normalize_region([0, 0, 720, 400]) == (0, 0, 720, 400)
    assert normalize_region((1, 2, 3, 4)) == (1, 2, 3, 4)


def test_normalize_string() -> None:
    assert normalize_region("0,0,720,400") == (0, 0, 720, 400)
    assert normalize_region(" 10, 20, 30, 40 ") == (10, 20, 30, 40)


def test_normalize_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match="region 需要"):
        normalize_region([0, 0, 720])


def test_normalize_rejects_non_integer() -> None:
    with pytest.raises(ValueError, match="region 需要"):
        normalize_region("a,b,c,d")
    with pytest.raises(ValueError, match="region 需要"):
        normalize_region([0, 0, "x", 4])