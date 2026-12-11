"""Minimal EmuLens Vision API client (standard library only)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read())


def health() -> dict:
    return _request("GET", "/health")


def devices() -> list[dict]:
    return _request("GET", "/devices")["devices"]


def submit_batch(serials: list[str]) -> list[str]:
    return _request("POST", "/ocr/batch", {"serials": serials})["task_ids"]


def task_status(task_id: str) -> dict:
    return _request("GET", f"/tasks/{task_id}")


def wait_result(task_id: str, timeout: float = 120.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return _request("GET", f"/results/{task_id}")
        except urllib.error.HTTPError as exc:
            if exc.code != 202:
                raise
        time.sleep(2)
    raise TimeoutError(f"任务 {task_id} 在 {timeout}s 内未完成")


if __name__ == "__main__":
    print("health:", health())
    online = [item["serial"] for item in devices() if item["state"] == "device"]
    print("online:", online)
    for task_id in submit_batch(online):
        result = wait_result(task_id)
        print(task_id, result["ocr"]["text_count"], result["ocr"]["duration_ms"])