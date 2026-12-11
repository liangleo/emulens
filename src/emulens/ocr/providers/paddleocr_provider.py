from __future__ import annotations

import os
import threading
from pathlib import Path

from paddleocr import PaddleOCR

from emulens.ocr.providers.base import TextItem


class PaddleOCRProvider:
    """PaddleOCR 3.x provider with lazy model initialization."""

    name = "paddleocr"

    def __init__(self, lang: str = "ch", device: str = "cpu") -> None:
        self.lang = lang
        self.device = device
        self._ocr: PaddleOCR | None = None
        self._lock = threading.Lock()

    @property
    def initialized(self) -> bool:
        return self._ocr is not None

    def initialize(self) -> None:
        if self._ocr is not None:
            return
        with self._lock:
            if self._ocr is not None:
                return

            kwargs: dict[str, object] = {
                "lang": self.lang,
                "device": self.device,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": False,
            }

            # Optional model variants, e.g. PP-OCRv6_small_det / PP-OCRv6_small_rec.
            det_name = os.getenv("PADDLE_OCR_DET_MODEL_NAME")
            rec_name = os.getenv("PADDLE_OCR_REC_MODEL_NAME")
            if det_name:
                kwargs["text_detection_model_name"] = det_name
            if rec_name:
                kwargs["text_recognition_model_name"] = rec_name

            # Optional project-local model directories. Only pass paths when configured.
            det_dir = os.getenv("PADDLE_OCR_DET_MODEL_DIR")
            rec_dir = os.getenv("PADDLE_OCR_REC_MODEL_DIR")
            if det_dir:
                kwargs["text_detection_model_dir"] = str(Path(det_dir).expanduser())
            if rec_dir:
                kwargs["text_recognition_model_dir"] = str(Path(rec_dir).expanduser())

            self._ocr = PaddleOCR(**kwargs)

    def recognize(self, image_path: Path) -> list[TextItem]:
        self.initialize()
        assert self._ocr is not None

        items: list[TextItem] = []
        for result in self._ocr.predict(str(image_path)):
            items.extend(self._items_from_result(result))
        return items

    @staticmethod
    def _items_from_result(result: object) -> list[TextItem]:
        payload = getattr(result, "json", None)
        if callable(payload):
            payload = payload()

        data = payload.get("res", payload) if isinstance(payload, dict) else {}
        if not isinstance(data, dict):
            data = {}

        texts = data.get("rec_texts") or []
        scores = data.get("rec_scores") or []
        boxes = data.get("rec_polys") or data.get("dt_polys") or []

        items = []
        for index, text in enumerate(texts):
            score = scores[index] if index < len(scores) else None
            box = boxes[index] if index < len(boxes) else None
            if hasattr(box, "tolist"):
                box = box.tolist()
            items.append(
                TextItem(
                    text=str(text),
                    confidence=float(score) if score is not None else None,
                    bbox=box,
                )
            )
        return items