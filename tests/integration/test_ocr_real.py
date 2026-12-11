"""Real-model OCR smoke test. Run with: EMULENS_RUN_OCR=1 uv run pytest -m integration"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from emulens.ocr import get_ocr_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("EMULENS_RUN_OCR"),
        reason="设置 EMULENS_RUN_OCR=1 才运行真实模型测试",
    ),
]

FIXTURE = Path(__file__).parent.parent / "fixtures" / "test.png"


def test_fixture_ocr_returns_known_texts() -> None:
    result = get_ocr_engine().predict(FIXTURE)

    texts = [item["text"] for item in result["ocr"]["items"]]
    assert result["image"]["width"] > 0
    assert result["ocr"]["duration_ms"] > 0
    assert result["ocr"]["text_count"] == len(texts)
    for expected in ("怪物图鉴", "腐蚀枪手", "腐化虫后"):
        assert expected in texts