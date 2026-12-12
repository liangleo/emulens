"""Python SDK for local EmuLens usage."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from emulens.adb_capture import _safe_serial, capture_screenshot
from emulens.adb_input import clear_text as adb_clear_text
from emulens.adb_input import keyevent as adb_keyevent
from emulens.adb_input import launch_app as adb_launch_app
from emulens.adb_input import swipe as adb_swipe
from emulens.adb_input import tap as adb_tap
from emulens.adb_input import tap_text as adb_tap_text
from emulens.adb_input import type_text as adb_type_text
from emulens.config import output_dir as default_output_dir
from emulens.emulator_manager import EmulatorManager
from emulens.flows import run_flow as run_flow_file
from emulens.ocr import get_ocr_engine
from emulens.scheduler import get_scheduler
from emulens.scheduler.operations import submit_batch as submit_batch_tasks
from emulens.vision.region import normalize_region
from emulens.vision.text_locator import find_text as locate_text


class EmuLens:
    def __init__(self, output_dir: str | Path | None = None) -> None:
        self._output_dir = (
            Path(output_dir) if output_dir is not None else default_output_dir()
        )
        self._manager = EmulatorManager()

    def devices(self, online_only: bool = True) -> list[dict[str, str]]:
        return self._manager.devices(online_only=online_only)

    def device_info(self, serial: str) -> dict[str, str | None]:
        return self._manager.info(serial)

    def capture(self, serial: str, output: str | Path | None = None) -> Path:
        target = Path(output) if output else self._output_dir / f"{_safe_serial(serial)}.png"
        self._manager.require_device(serial)
        return capture_screenshot(serial, target)

    def ocr_image(
        self,
        image: str | Path,
        *,
        device: dict[str, str] | None = None,
        region: list[int] | None = None,
    ) -> dict[str, Any]:
        return get_ocr_engine().predict(
            image,
            device=device,
            region=normalize_region(region),
        )

    def ocr_device(
        self,
        serial: str,
        *,
        output_dir: str | Path | None = None,
        region: list[int] | None = None,
    ) -> dict[str, Any]:
        target = Path(output_dir or self._output_dir) / f"{_safe_serial(serial)}.png"
        path = capture_screenshot(serial, target)
        return get_ocr_engine().predict(
            path,
            device={"serial": serial},
            region=normalize_region(region),
        )

    def find_text(
        self,
        image: str | Path,
        keyword: str,
        *,
        region: list[int] | None = None,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        result = self.ocr_image(image, region=region)
        return locate_text(result["ocr"]["items"], keyword, **kwargs)

    def find_text_coordinates(
        self, image: str | Path, keyword: str, **kwargs: Any
    ) -> list[list[int]]:
        return [
            list(item["center"])
            for item in self.find_text(image, keyword, **kwargs)
            if item.get("center")
        ]

    def tap(self, serial: str, x: int, y: int) -> dict[str, Any]:
        return adb_tap(serial, x, y)

    def tap_text(self, serial: str, keyword: str, **kwargs: Any) -> dict[str, Any]:
        return adb_tap_text(serial, keyword, output_dir=self._output_dir, **kwargs)

    def swipe(
        self, serial: str, x1: int, y1: int, x2: int, y2: int, **kwargs: Any
    ) -> dict[str, Any]:
        return adb_swipe(serial, x1, y1, x2, y2, **kwargs)

    def type_text(self, serial: str, text: str, **kwargs: Any) -> dict[str, Any]:
        return adb_type_text(serial, text, **kwargs)

    def keyevent(self, serial: str, key: str | int, **kwargs: Any) -> dict[str, Any]:
        return adb_keyevent(serial, key, **kwargs)

    def clear_text(self, serial: str, count: int = 32, **kwargs: Any) -> dict[str, Any]:
        return adb_clear_text(serial, count, **kwargs)

    def launch_app(
        self, serial: str, package: str, **kwargs: Any
    ) -> dict[str, Any]:
        return adb_launch_app(serial, package, **kwargs)

    def run_flow(
        self,
        path: str | Path,
        *,
        serial: str,
        variables: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return run_flow_file(
            path,
            serial=serial,
            variables=variables,
            output_dir=self._output_dir / "flows",
        )

    def submit_batch(
        self,
        serials: list[str],
        *,
        output_dir: str | Path | None = None,
        region: list[int] | None = None,
    ) -> list[str]:
        return submit_batch_tasks(
            get_scheduler(),
            serials,
            output_dir=output_dir or self._output_dir / "captures",
            region=normalize_region(region),
        )

    def task_status(self, task_id: str) -> dict[str, Any]:
        return get_scheduler().get(task_id)

    def result(self, task_id: str) -> Any:
        return get_scheduler().result(task_id)

    def wait(self, task_id: str, timeout: float | None = None) -> dict[str, Any]:
        return get_scheduler().wait(task_id, timeout)