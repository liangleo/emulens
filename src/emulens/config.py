"""Environment-driven settings for EmuLens."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROVIDER = "paddleocr"
DEFAULT_MAX_IMAGE_SIZE = 1920
DEFAULT_OUTPUT_DIR = "output"


def output_dir() -> Path:
    """Root output directory; EMULENS_OUTPUT_DIR overrides the cwd-relative default."""
    return Path(os.environ.get("EMULENS_OUTPUT_DIR", DEFAULT_OUTPUT_DIR)).expanduser()


@dataclass(frozen=True)
class Settings:
    ocr_provider: str = DEFAULT_PROVIDER
    max_image_size: int = DEFAULT_MAX_IMAGE_SIZE


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    values = os.environ if env is None else env
    provider = values.get("EMULENS_OCR_PROVIDER", "").strip() or DEFAULT_PROVIDER

    raw_size = values.get("EMULENS_MAX_IMAGE_SIZE", str(DEFAULT_MAX_IMAGE_SIZE)).strip()
    try:
        max_image_size = int(raw_size)
    except ValueError as exc:
        raise ValueError(f"EMULENS_MAX_IMAGE_SIZE 必须是整数：{raw_size}") from exc
    if max_image_size < 0:
        raise ValueError(f"EMULENS_MAX_IMAGE_SIZE 不能为负数：{max_image_size}")

    return Settings(ocr_provider=provider, max_image_size=max_image_size)