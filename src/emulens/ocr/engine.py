from __future__ import annotations

import os
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from emulens.config import load_settings
from emulens.image_processor import load_image, resize_if_needed, save_image
from emulens.ocr.providers import create_provider
from emulens.ocr.providers.base import OCRProvider, TextItem


class OCREngine:
    """Runs a pluggable OCR provider and returns the standardized EmuLens result."""

    def __init__(
        self,
        provider: OCRProvider | None = None,
        max_image_size: int | None = None,
    ) -> None:
        settings = load_settings()
        self._provider = (
            provider if provider is not None else create_provider(settings.ocr_provider)
        )
        self._max_image_size = (
            settings.max_image_size if max_image_size is None else max_image_size
        )
        # PaddleOCR predictor 不是线程安全的；多 worker 并行时在这里串行化
        self._lock = threading.Lock()

    def predict(
        self,
        image: str | Path,
        *,
        task_id: str | None = None,
        device: dict[str, Any] | None = None,
        min_confidence: float | None = None,
        region: tuple[int, int, int, int] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            return self._predict(
                image,
                task_id=task_id,
                device=device,
                min_confidence=min_confidence,
                region=region,
            )

    def _predict(
        self,
        image: str | Path,
        *,
        task_id: str | None = None,
        device: dict[str, Any] | None = None,
        min_confidence: float | None = None,
        region: tuple[int, int, int, int] | None = None,
    ) -> dict[str, Any]:
        image_path = Path(image).expanduser().resolve()
        if not image_path.is_file():
            raise FileNotFoundError(f"图片不存在：{image_path}")

        original = load_image(image_path)
        offset = (0, 0)
        if region is not None:
            x, y, width, height = self._validate_region(region, original.shape)
            crop = original[y : y + height, x : x + width]
            resized = self._resize(crop)
            scale = resized.shape[1] / crop.shape[1]
            work_path, scale = self._write_temp(resized, scale)
            offset = (x, y)
        else:
            work_path, scale = self._prepare(original, image_path)

        was_initialized = self._provider.initialized
        init_started = time.perf_counter()
        self._provider.initialize()
        init_ms = 0.0 if was_initialized else (time.perf_counter() - init_started) * 1000

        try:
            started = time.perf_counter()
            items = self._provider.recognize(work_path)
            duration_ms = (time.perf_counter() - started) * 1000
        finally:
            if work_path != image_path:
                work_path.unlink(missing_ok=True)

        if min_confidence is not None:
            items = [
                item
                for item in items
                if item.confidence is None or item.confidence >= min_confidence
            ]

        height, width = original.shape[:2]
        payload_items = [self._item_to_dict(item, scale, offset) for item in items]

        return {
            "schema_version": "1.0",
            "task_id": task_id or f"task-{uuid4().hex[:12]}",
            "device": device,
            "image": {"width": int(width), "height": int(height), "path": str(image_path)},
            "ocr": {
                "engine": self._provider.name,
                "init_duration_ms": round(init_ms, 3),
                "duration_ms": round(duration_ms, 3),
                "text_count": len(payload_items),
                "items": payload_items,
            },
            "status": "success",
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

    def _prepare(self, image: Any, source: Path) -> tuple[Path, float]:
        """Downscale oversized images; return the OCR path and its scale factor."""
        resized = self._resize(image)
        if resized is image:
            return source, 1.0
        return OCREngine._write_temp(resized, resized.shape[1] / image.shape[1])

    def _resize(self, image: Any) -> Any:
        if self._max_image_size <= 0:
            return image
        return resize_if_needed(image, self._max_image_size, self._max_image_size)

    @staticmethod
    def _write_temp(image: Any, scale: float) -> tuple[Path, float]:
        fd, tmp_name = tempfile.mkstemp(prefix="emulens-", suffix=".png")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            save_image(image, tmp_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return tmp_path, scale

    @staticmethod
    def _validate_region(
        region: tuple[int, int, int, int], shape: tuple[int, ...]
    ) -> tuple[int, int, int, int]:
        x, y, width, height = region
        image_height, image_width = shape[:2]
        if (
            width <= 0
            or height <= 0
            or x < 0
            or y < 0
            or x + width > image_width
            or y + height > image_height
        ):
            raise ValueError(
                f"无效区域：{region}（图像 {image_width}x{image_height}）"
            )
        return x, y, width, height

    @staticmethod
    def _item_to_dict(
        item: TextItem, scale: float, offset: tuple[int, int] = (0, 0)
    ) -> dict[str, Any]:
        bbox = item.bbox
        center = None
        if bbox:
            bbox = [
                [
                    round(point[0] / scale) + offset[0],
                    round(point[1] / scale) + offset[1],
                ]
                for point in bbox
            ]
            center = [
                round(sum(point[0] for point in bbox) / len(bbox)),
                round(sum(point[1] for point in bbox) / len(bbox)),
            ]
        return {"text": item.text, "confidence": item.confidence, "bbox": bbox, "center": center}


# Shared lazy singleton for the HTTP service and MCP server.
_engine: OCREngine | None = None
_engine_lock = threading.Lock()


def get_ocr_engine() -> OCREngine:
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = OCREngine()
    return _engine