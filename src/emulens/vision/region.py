"""Normalize OCR region values from strings or sequences."""

from __future__ import annotations

from collections.abc import Sequence

Region = tuple[int, int, int, int]


def normalize_region(value: str | Sequence[int] | None) -> Region | None:
    """Return (x, y, w, h); accept "x,y,w,h" or a 4-item sequence."""
    if value is None:
        return None
    parts = value.split(",") if isinstance(value, str) else list(value)
    if len(parts) != 4:
        raise ValueError("region 需要 [x, y, w, h] 或 x,y,w,h")
    try:
        x, y, width, height = (int(part) for part in parts)
    except (TypeError, ValueError) as exc:
        raise ValueError("region 需要 4 个整数") from exc
    return (x, y, width, height)