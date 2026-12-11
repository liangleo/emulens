from __future__ import annotations

from emulens.vision.text_locator import find_text, find_text_center, sort_text_items

ITEMS = [
    {
        "text": "按钮",
        "confidence": 0.95,
        "bbox": [[0, 0], [20, 0], [20, 20], [0, 20]],
        "center": [10, 10],
    },
    {
        "text": "开始游戏",
        "confidence": 0.99,
        "bbox": [[90, 0], [150, 0], [150, 20], [90, 20]],
        "center": [120, 10],
    },
    {
        "text": "Start Game",
        "confidence": 0.8,
        "bbox": [[0, 40], [80, 40], [80, 60], [0, 60]],
        "center": [40, 50],
    },
]


def test_contains_matches_substring() -> None:
    assert [item["text"] for item in find_text(ITEMS, "游戏")] == ["开始游戏"]


def test_exact_requires_full_match() -> None:
    assert [item["text"] for item in find_text(ITEMS, "开始游戏", mode="exact")] == [
        "开始游戏"
    ]
    assert find_text(ITEMS, "游戏", mode="exact") == []


def test_ignore_case_for_latin_text() -> None:
    matches = find_text(ITEMS, "start game", ignore_case=True)
    assert [item["text"] for item in matches] == ["Start Game"]


def test_fuzzy_matches_similar_text() -> None:
    matches = find_text(ITEMS, "开始游战", mode="fuzzy", threshold=0.6)
    assert [item["text"] for item in matches] == ["开始游戏"]


def test_filters_by_min_confidence() -> None:
    matches = find_text(ITEMS, "Game", min_confidence=0.9)
    assert matches == []


def test_empty_keyword_returns_empty() -> None:
    assert find_text(ITEMS, "") == []


def test_find_text_center_returns_first_match() -> None:
    assert find_text_center(ITEMS, "开始游戏") == [120, 10]
    assert find_text_center(ITEMS, "不存在") is None


def test_sort_text_items_reading_order() -> None:
    shuffled = [ITEMS[2], ITEMS[1], ITEMS[0]]

    ordered = sort_text_items(shuffled)

    assert [item["text"] for item in ordered] == ["按钮", "开始游戏", "Start Game"]


def test_sort_handles_items_without_center() -> None:
    partial = [{"text": "no center", "confidence": 0.5}, ITEMS[0]]

    ordered = sort_text_items(partial)

    assert ordered[-1]["text"] == "no center"