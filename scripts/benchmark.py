"""Benchmark: capture + OCR all online devices through the task scheduler."""

from __future__ import annotations

import json
import time

from emulens.adb_capture import list_devices
from emulens.config import output_dir as default_output_dir
from emulens.scheduler import TaskScheduler
from emulens.scheduler.operations import submit_batch


def main() -> None:
    serials = [
        device["serial"] for device in list_devices() if device["state"] == "device"
    ]
    if not serials:
        print("没有在线设备，跳过基准测试。")
        return

    scheduler = TaskScheduler()
    try:
        started = time.perf_counter()
        task_ids = submit_batch(scheduler, serials)
        tasks = [scheduler.wait(task_id) for task_id in task_ids]
        total_ms = round((time.perf_counter() - started) * 1000, 3)
        stats = scheduler.stats()
    finally:
        scheduler.shutdown()

    report = {
        "devices": len(serials),
        "success": sum(1 for task in tasks if task["status"] == "success"),
        "failed": sum(1 for task in tasks if task["status"] == "failed"),
        "total_duration_ms": total_ms,
        "tasks": [
            {
                "serial": (task["device"] or {}).get("serial"),
                "status": task["status"],
                "duration_ms": task["duration_ms"],
                "text_count": ((task["result"] or {}).get("ocr") or {}).get("text_count"),
                "error": task["error"],
            }
            for task in tasks
        ],
        "stats": stats,
    }

    output = default_output_dir() / "benchmark.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"报告：{output.resolve()}")


if __name__ == "__main__":
    main()