"""Small, optional image preparation helpers (OpenCV)."""

from __future__ import annotations

from pathlib import Path

import cv2


def load_image(path: str | Path):
    image_path = Path(path).expanduser()
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"无法读取图片：{image_path.resolve()}")
    return image


def resize_if_needed(image, max_width: int = 1920, max_height: int = 1920):
    """Downscale oversized images while preserving aspect ratio; never upscale."""
    height, width = image.shape[:2]
    scale = min(max_width / width, max_height / height, 1.0)
    if scale >= 1.0:
        return image
    new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


def save_image(image, output: str | Path) -> Path:
    target = Path(output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(target), image):
        raise OSError(f"图片写入失败：{target}")
    return target
