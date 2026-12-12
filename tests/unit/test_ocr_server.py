from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

import emulens.ocr_server as server_module
from emulens.ocr_server import app

client = TestClient(app)


def test_device_info_route(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "get_device_info",
        lambda serial: {"serial": serial, "model": "Pixel 8"},
    )

    response = client.get("/devices/emulator-5554")

    assert response.status_code == 200
    assert response.json() == {"serial": "emulator-5554", "model": "Pixel 8"}


def test_device_info_offline_returns_404(monkeypatch) -> None:
    def offline(serial: str) -> dict:
        raise RuntimeError(f"设备未连接或未授权：{serial}")

    monkeypatch.setattr(server_module, "get_device_info", offline)

    response = client.get("/devices/192.168.1.2:5555")

    assert response.status_code == 404

def test_upload_too_large_returns_413(monkeypatch) -> None:
    monkeypatch.setattr(server_module, "MAX_UPLOAD_BYTES", 4)

    response = client.post("/ocr", files={"file": ("a.png", b"12345", "image/png")})

    assert response.status_code == 413
    body = response.json()
    assert body["status"] == "error"
    assert body["error"]["code"] == "INVALID_REQUEST"


def test_empty_upload_returns_400() -> None:
    response = client.post("/ocr", files={"file": ("a.png", b"", "image/png")})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_capture_endpoint(monkeypatch, tmp_path) -> None:
    target = tmp_path / "screen.png"
    target.write_bytes(b"png")
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, output: target
    )

    response = client.post("/devices/emulator-5554/capture")

    assert response.status_code == 200
    assert response.json() == {
        "serial": "emulator-5554",
        "status": "success",
        "path": str(target),
    }


def test_batch_endpoint_returns_task_ids(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "submit_batch",
        lambda scheduler, serials, *, region=None: ["t1", "t2"],
    )

    response = client.post("/ocr/batch", json={"serials": ["a", "b"]})

    assert response.status_code == 200
    assert response.json() == {"status": "queued", "task_ids": ["t1", "t2"]}


def test_batch_endpoint_rejects_empty_serials() -> None:
    response = client.post("/ocr/batch", json={"serials": []})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_task_submit_ocr_image(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module, "submit_ocr", lambda scheduler, image, device=None: "t-1"
    )

    response = client.post("/tasks", json={"type": "ocr_image", "image_path": "a.png"})

    assert response.status_code == 200
    assert response.json() == {"status": "queued", "task_id": "t-1"}


def test_task_submit_requires_fields() -> None:
    response = client.post("/tasks", json={"type": "ocr_image"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


class StubScheduler:
    def __init__(self, task: dict | None) -> None:
        self._task = task

    def get(self, task_id: str) -> dict:
        if self._task is None:
            raise KeyError(f"任务不存在：{task_id}")
        return self._task


def test_task_status(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "get_scheduler",
        lambda: StubScheduler({"task_id": "t", "status": "running"}),
    )

    response = client.get("/tasks/t")

    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_task_status_not_found(monkeypatch) -> None:
    monkeypatch.setattr(server_module, "get_scheduler", lambda: StubScheduler(None))

    response = client.get("/tasks/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_results_running_returns_202(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "get_scheduler",
        lambda: StubScheduler({"task_id": "t", "status": "running"}),
    )

    response = client.get("/results/t")

    assert response.status_code == 202
    assert response.json()["status"] == "running"


def test_results_success_returns_result(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "get_scheduler",
        lambda: StubScheduler({"status": "success", "result": {"x": 1}}),
    )

    response = client.get("/results/t")

    assert response.status_code == 200
    assert response.json() == {"x": 1}


def test_results_failed_returns_409(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "get_scheduler",
        lambda: StubScheduler({"status": "failed", "error": "boom"}),
    )

    response = client.get("/results/t")

    assert response.status_code == 409
    assert response.json()["error"] == {"code": "TASK_FAILED", "message": "boom"}


def test_vision_find_endpoint(monkeypatch) -> None:
    class FakeEngine:
        def predict(self, image, region=None):
            return {
                "ocr": {
                    "items": [
                        {
                            "text": "开始游戏",
                            "confidence": 0.99,
                            "bbox": [[0, 0], [10, 0], [10, 10], [0, 10]],
                            "center": [5, 5],
                        },
                        {"text": "设置", "confidence": 0.9, "bbox": None, "center": None},
                    ]
                }
            }

    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: FakeEngine())

    response = client.post("/vision/find", json={"image_path": "a.png", "keyword": "游戏"})

    assert response.status_code == 200
    assert response.json()["matches"][0]["text"] == "开始游戏"


def test_vision_find_missing_image_returns_404(monkeypatch) -> None:
    class FakeEngine:
        def predict(self, image, region=None):
            raise FileNotFoundError("图片不存在：a.png")

    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: FakeEngine())

    response = client.post("/vision/find", json={"image_path": "a.png", "keyword": "x"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "IMAGE_NOT_FOUND"


def test_task_submit_queue_full_returns_503(monkeypatch) -> None:
    def full(*args, **kwargs):
        raise RuntimeError("任务队列已满")

    monkeypatch.setattr(server_module, "submit_ocr", full)

    response = client.post("/tasks", json={"type": "ocr_image", "image_path": "a.png"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TASK_QUEUE_FULL"


def test_tap_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "tap",
        lambda serial, x, y: {"serial": serial, "x": x, "y": y, "status": "success"},
    )

    response = client.post("/devices/emulator-5554/tap", json={"x": 10, "y": 20})

    assert response.status_code == 200
    assert response.json() == {
        "serial": "emulator-5554",
        "x": 10,
        "y": 20,
        "status": "success",
    }


def test_tap_endpoint_rejects_invalid_coordinates(monkeypatch) -> None:
    def reject(serial, x, y):
        raise ValueError(f"坐标必须为非负整数：({x}, {y})")

    monkeypatch.setattr(server_module, "tap", reject)

    response = client.post("/devices/emulator-5554/tap", json={"x": -1, "y": 20})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_tap_text_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "tap_text",
        lambda *args, **kwargs: {
            "serial": "emulator-5554",
            "keyword": "确定",
            "x": 1,
            "y": 2,
            "status": "success",
        },
    )

    response = client.post("/devices/emulator-5554/tap_text", json={"keyword": "确定"})

    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_tap_text_not_found_returns_404(monkeypatch) -> None:
    def missing(*args, **kwargs):
        raise RuntimeError("未找到文本：确定")

    monkeypatch.setattr(server_module, "tap_text", missing)

    response = client.post("/devices/emulator-5554/tap_text", json={"keyword": "确定"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TEXT_NOT_FOUND"


def test_tap_text_rejects_unknown_mode(monkeypatch) -> None:
    response = client.post(
        "/devices/emulator-5554/tap_text", json={"keyword": "x", "mode": "regex"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_swipe_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "swipe",
        lambda serial, x1, y1, x2, y2, *, duration_ms=300: {
            "serial": serial,
            "from": [x1, y1],
            "to": [x2, y2],
            "duration_ms": duration_ms,
            "status": "success",
        },
    )

    response = client.post(
        "/devices/emulator-5554/swipe",
        json={"x1": 10, "y1": 900, "x2": 10, "y2": 200, "duration_ms": 500},
    )

    assert response.status_code == 200
    assert response.json()["duration_ms"] == 500
    assert response.json()["from"] == [10, 900]


def test_type_text_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "type_text",
        lambda serial, text: {"serial": serial, "text": text, "status": "success"},
    )

    response = client.post("/devices/emulator-5554/type_text", json={"text": "hello"})

    assert response.status_code == 200
    assert response.json()["text"] == "hello"


def test_type_text_empty_returns_400(monkeypatch) -> None:
    def reject(serial: str, text: str) -> dict:
        raise ValueError("输入文本不能为空")

    monkeypatch.setattr(server_module, "type_text", reject)

    response = client.post("/devices/emulator-5554/type_text", json={"text": ""})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_keyevent_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "keyevent",
        lambda serial, key: {"serial": serial, "key": key, "status": "success"},
    )

    response = client.post("/devices/emulator-5554/keyevent", json={"key": "back"})

    assert response.status_code == 200
    assert response.json()["key"] == "back"


def test_clear_text_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "clear_text",
        lambda serial, count=32: {"serial": serial, "count": count, "status": "success"},
    )

    response = client.post(
        "/devices/emulator-5554/clear_text", json={"count": 5}
    )

    assert response.status_code == 200
    assert response.json()["count"] == 5


def test_clear_text_negative_count_returns_400(monkeypatch) -> None:
    def reject(serial: str, count: int = 32) -> dict:
        raise ValueError("count 不能为负数")

    monkeypatch.setattr(server_module, "clear_text", reject)

    response = client.post(
        "/devices/emulator-5554/clear_text", json={"count": -1}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_launch_app_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(
        server_module,
        "launch_app",
        lambda serial, package: {
            "serial": serial,
            "package": package,
            "component": None,
            "status": "success",
        },
    )

    response = client.post(
        "/devices/emulator-5554/launch_app", json={"package": "com.example.app"}
    )

    assert response.status_code == 200
    assert response.json()["package"] == "com.example.app"


def test_launch_app_empty_package_returns_400(monkeypatch) -> None:
    def reject(serial: str, package: str) -> dict:
        raise ValueError("package 不能为空")

    monkeypatch.setattr(server_module, "launch_app", reject)

    response = client.post("/devices/emulator-5554/launch_app", json={"package": ""})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


class _CaptureEngine:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def predict(self, image, device=None, region=None) -> dict:
        self.calls.append({"image": str(image), "device": device, "region": region})
        return {"ocr": {"items": []}}


def test_ocr_capture_passes_region(monkeypatch) -> None:
    engine = _CaptureEngine()
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, target: target
    )
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    response = client.post("/ocr/capture?serial=emulator-5554&region=0,0,100,50")

    assert response.status_code == 200
    assert engine.calls[0]["region"] == (0, 0, 100, 50)
    assert engine.calls[0]["device"] == {"serial": "emulator-5554"}


def test_ocr_capture_without_region_passes_none(monkeypatch) -> None:
    engine = _CaptureEngine()
    monkeypatch.setattr(
        server_module, "capture_screenshot", lambda serial, target: target
    )
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    client.post("/ocr/capture?serial=emulator-5554")

    assert engine.calls[0]["region"] is None


def test_ocr_capture_rejects_bad_region() -> None:
    response = client.post("/ocr/capture?serial=emulator-5554&region=0,0,100")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_ocr_capture_rejects_non_integer_region() -> None:
    response = client.post("/ocr/capture?serial=emulator-5554&region=a,b,c,d")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_type_text_missing_adbkeyboard_returns_400(monkeypatch) -> None:
    def missing(serial: str, text: str) -> dict:
        raise RuntimeError(
            "输入非 ASCII 文本需要安装并启用 ADBKeyboard："
            "APK 见 examples/ime/，运行 scripts/setup-adbkeyboard.sh <serial>"
        )

    monkeypatch.setattr(server_module, "type_text", missing)

    response = client.post("/devices/emulator-5554/type_text", json={"text": "中文"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "ADBKEYBOARD_REQUIRED"


def test_ocr_capture_sanitizes_serial(monkeypatch) -> None:
    captured: dict = {}

    def fake_capture(serial: str, target):
        captured["target"] = Path(target)
        return target

    monkeypatch.setattr(server_module, "capture_screenshot", fake_capture)
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: _CaptureEngine())

    client.post("/ocr/capture?serial=../evil")

    assert captured["target"].parent == Path("output")
    assert "/" not in captured["target"].name


def test_ocr_upload_passes_region(monkeypatch) -> None:
    engine = _CaptureEngine()
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: engine)

    response = client.post(
        "/ocr?region=0,0,10,10",
        files={"file": ("a.png", b"123", "image/png")},
    )

    assert response.status_code == 200
    assert engine.calls[0]["region"] == (0, 0, 10, 10)


def test_ocr_upload_rejects_bad_region(monkeypatch) -> None:
    response = client.post(
        "/ocr?region=0,0,10",
        files={"file": ("a.png", b"123", "image/png")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_ocr_batch_passes_region(monkeypatch) -> None:
    captured: dict = {}

    def fake_submit(scheduler, serials, *, region=None):
        captured.update(serials=serials, region=region)
        return ["t1"]

    monkeypatch.setattr(server_module, "submit_batch", fake_submit)

    response = client.post(
        "/ocr/batch", json={"serials": ["a"], "region": [0, 0, 10, 10]}
    )

    assert response.status_code == 200
    assert captured["region"] == (0, 0, 10, 10)


def test_ocr_batch_rejects_bad_region(monkeypatch) -> None:
    response = client.post(
        "/ocr/batch", json={"serials": ["a"], "region": [0, 0, 10]}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_ocr_capture_honors_output_env(monkeypatch, tmp_path) -> None:
    captured: dict = {}

    def fake_capture(serial: str, target):
        captured["target"] = Path(target)
        return target

    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setattr(server_module, "capture_screenshot", fake_capture)
    monkeypatch.setattr(server_module, "get_ocr_engine", lambda: _CaptureEngine())

    client.post("/ocr/capture?serial=emulator-5554")

    assert captured["target"].parent == tmp_path / "out"
