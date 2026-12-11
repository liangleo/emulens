"""Text locating helpers over standardized OCR items."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

MODES = ("contains", "exact", "fuzzy")


def find_text(
    items: list[dict[str, Any]],
    keyword: str,
    *,
    mode: str = "contains",
    ignore_case: bool = False,
    min_confidence: float | None = None,
    threshold: float = 0.6,
) -> list[dict[str, Any]]:
    if not keyword:
        return []
    if mode not in MODES:
        raise ValueError(f"未知匹配模式：{mode}")

    needle = keyword.lower() if ignore_case else keyword
    matches: list[dict[str, Any]] = []
    for item in items:
        text = str(item.get("text", ""))
        haystack = text.lower() if ignore_case else text
        if mode == "contains":
            hit = needle in haystack
        elif mode == "exact":
            hit = haystack == needle
        else:
            hit = SequenceMatcher(None, needle, haystack).ratio() >= threshold

        if not hit:
            continue
        confidence = item.get("confidence")
        if (
            min_confidence is not None
            and confidence is not None
            and confidence < min_confidence
        ):
            continue
        matches.append(dict(item))
    return matches


def item_center(item: dict[str, Any]) -> list[int] | None:
    center = item.get("center")
    if center:
        return list(center)

    bbox = item.get("bbox")
    if bbox:
        return [
            round(sum(point[0] for point in bbox) / len(bbox)),
            round(sum(point[1] for point in bbox) / len(bbox)),
        ]
    return None


def find_text_center(
    items: list[dict[str, Any]], keyword: str, **kwargs: Any
) -> list[int] | None:
    matches = find_text(items, keyword, **kwargs)
    if not matches:
        return None
    return item_center(matches[0])


def sort_text_items(
    items: list[dict[str, Any]], row_tolerance: int = 10
) -> list[dict[str, Any]]:
    def key(item: dict[str, Any]) -> tuple[int, int, int, int]:
        center = item.get("center")
        if not center:
            return (1, 0, 0, 0)
        return (0, round(center[1] / row_tolerance), center[0], center[1])

    return sorted(items, key=key)