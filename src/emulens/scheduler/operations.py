"""Convenience task builders for OCR and device capture."""

from __future__ import annotations

from pathlib import Path

from emulens.adb_capture import _safe_serial, capture_screenshot
from emulens.ocr import get_ocr_engine
from emulens.scheduler.scheduler import TaskScheduler


def submit_ocr(
    scheduler: TaskScheduler,
    image: str | Path,
    *,
    device: dict[str, str] | None = None,
    region: tuple[int, int, int, int] | None = None,
) -> str:
    return scheduler.submit(
        "ocr",
        lambda: get_ocr_engine().predict(image, device=device, region=region),
        device=device,
    )


def submit_device_ocr(
    scheduler: TaskScheduler,
    serial: str,
    *,
    output_dir: str | Path = "output/captures",
    region: tuple[int, int, int, int] | None = None,
) -> str:
    target = Path(output_dir) / f"{_safe_serial(serial)}.png"

    def run() -> dict:
        path = capture_screenshot(serial, target)
        return get_ocr_engine().predict(
            path, device={"serial": serial}, region=region
        )

    return scheduler.submit(
        "device_ocr", run, device={"serial": serial}, max_retries=2
    )


def submit_batch(
    scheduler: TaskScheduler,
    serials: list[str],
    *,
    output_dir: str | Path = "output/captures",
    region: tuple[int, int, int, int] | None = None,
) -> list[str]:
    return [
        submit_device_ocr(scheduler, serial, output_dir=output_dir, region=region)
        for serial in serials
    ]