"""FastAPI endpoints for local OCR, device capture and task management."""

from __future__ import annotations

import tempfile
from importlib.metadata import version as package_version
from pathlib import Path

from fastapi import FastAPI, File, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from emulens.adb_capture import (
    _safe_serial,
    capture_screenshot,
    get_device_info,
    list_devices,
)
from emulens.adb_input import (
    clear_text,
    keyevent,
    launch_app,
    swipe,
    tap,
    tap_text,
    type_text,
)
from emulens.ocr import get_ocr_engine
from emulens.scheduler import get_scheduler
from emulens.scheduler.operations import submit_batch, submit_device_ocr, submit_ocr
from emulens.vision.text_locator import MODES, find_text

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

app = FastAPI(
    title="EmuLens Vision API",
    version=package_version("emulens"),
    description="Local OCR, Android device capture and task API",
)


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message


class BatchRequest(BaseModel):
    serials: list[str]
    region: list[int] | None = None


class TaskRequest(BaseModel):
    type: str
    image_path: str | None = None
    serial: str | None = None


class VisionFindRequest(BaseModel):
    image_path: str
    keyword: str
    mode: str = "contains"
    ignore_case: bool = False
    min_confidence: float | None = None
    region: list[int] | None = None


class TapRequest(BaseModel):
    x: int
    y: int


class TapTextRequest(BaseModel):
    keyword: str
    mode: str = "contains"
    ignore_case: bool = False
    min_confidence: float | None = None
    region: list[int] | None = None


class SwipeRequest(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    duration_ms: int = 300


class TypeTextRequest(BaseModel):
    text: str


class KeyEventRequest(BaseModel):
    key: str | int


class ClearTextRequest(BaseModel):
    count: int = 32


class LaunchAppRequest(BaseModel):
    package: str


@app.exception_handler(ApiError)
async def handle_api_error(request, exc: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "schema_version": "1.0",
            "status": "error",
            "error": {"code": exc.code, "message": exc.message},
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "schema_version": "1.0",
            "status": "error",
            "error": {"code": "INVALID_REQUEST", "message": str(exc)},
        },
    )


def _raise_for(exc: Exception) -> None:
    message = str(exc)
    if "未找到文本" in message:
        raise ApiError(404, "TEXT_NOT_FOUND", message) from exc
    if "ADBKeyboard" in message:
        raise ApiError(400, "ADBKEYBOARD_REQUIRED", message) from exc
    if isinstance(exc, FileNotFoundError):
        raise ApiError(404, "IMAGE_NOT_FOUND", message) from exc
    if isinstance(exc, ValueError):
        raise ApiError(400, "INVALID_IMAGE", message) from exc
    if "超时" in message:
        raise ApiError(504, "ADB_TIMEOUT", message) from exc
    if any(marker in message for marker in ("未连接", "未授权", "offline", "not found")):
        raise ApiError(404, "DEVICE_OFFLINE", message) from exc
    if "adb" in message.lower() or "ADB" in message:
        raise ApiError(500, "ADB_ERROR", message) from exc
    raise ApiError(500, "OCR_FAILED", message) from exc


def _parse_region(region: str | None) -> tuple[int, int, int, int] | None:
    if region is None:
        return None
    parts = region.split(",")
    if len(parts) != 4:
        raise ApiError(400, "INVALID_REQUEST", "region 需要 x,y,w,h")
    try:
        values = tuple(int(part) for part in parts)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", "region 需要 4 个整数") from exc
    return values  # type: ignore[return-value]


@app.get("/health")
def health():
    return {"status": "ok", "service": "emulens"}


@app.get("/devices")
def devices():
    try:
        return {"devices": list_devices()}
    except RuntimeError as exc:
        _raise_for(exc)


@app.get("/devices/{serial}")
def device_info(serial: str):
    try:
        return get_device_info(serial)
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/capture")
def capture_device(serial: str):
    target = Path("output") / f"{_safe_serial(serial)}.png"
    try:
        path = capture_screenshot(serial, target)
    except RuntimeError as exc:
        _raise_for(exc)
    return {"serial": serial, "status": "success", "path": str(path)}


@app.post("/devices/{serial}/tap")
def tap_device(serial: str, payload: TapRequest):
    try:
        return tap(serial, payload.x, payload.y)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/tap_text")
def tap_text_device(serial: str, payload: TapTextRequest):
    if payload.mode not in MODES:
        raise ApiError(400, "INVALID_REQUEST", f"未知匹配模式：{payload.mode}")
    if payload.region is not None and len(payload.region) != 4:
        raise ApiError(400, "INVALID_REQUEST", "region 需要 [x, y, w, h]")

    try:
        return tap_text(
            serial,
            payload.keyword,
            mode=payload.mode,
            ignore_case=payload.ignore_case,
            min_confidence=payload.min_confidence,
            region=tuple(payload.region) if payload.region else None,
        )
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/swipe")
def swipe_device(serial: str, payload: SwipeRequest):
    try:
        return swipe(
            serial,
            payload.x1,
            payload.y1,
            payload.x2,
            payload.y2,
            duration_ms=payload.duration_ms,
        )
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/type_text")
def type_text_device(serial: str, payload: TypeTextRequest):
    try:
        return type_text(serial, payload.text)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/keyevent")
def keyevent_device(serial: str, payload: KeyEventRequest):
    try:
        return keyevent(serial, payload.key)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/clear_text")
def clear_text_device(serial: str, payload: ClearTextRequest):
    try:
        return clear_text(serial, payload.count)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/devices/{serial}/launch_app")
def launch_app_device(serial: str, payload: LaunchAppRequest):
    try:
        return launch_app(serial, payload.package)
    except ValueError as exc:
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    except RuntimeError as exc:
        _raise_for(exc)


@app.post("/ocr")
async def ocr_upload(
    file: UploadFile = File(...),
    region: str | None = Query(None, description="识别区域 x,y,w,h"),
):
    parsed_region = _parse_region(region)
    suffix = Path(file.filename or "upload.png").suffix or ".png"
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise ApiError(400, "INVALID_REQUEST", "上传文件为空")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "INVALID_REQUEST", "上传文件超过大小上限")

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
        temp.write(content)
        temp_path = Path(temp.name)
    try:
        return get_ocr_engine().predict(temp_path, region=parsed_region)
    except Exception as exc:
        _raise_for(exc)
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/ocr/capture")
def ocr_capture(
    serial: str = Query(..., description="ADB serial，例如 emulator-5554"),
    region: str | None = Query(None, description="识别区域 x,y,w,h"),
):
    parsed_region = _parse_region(region)
    target = Path("output") / f"{_safe_serial(serial)}_capture.png"
    try:
        image_path = capture_screenshot(serial, target)
        return get_ocr_engine().predict(
            image_path,
            device={"serial": serial},
            region=parsed_region,
        )
    except Exception as exc:
        _raise_for(exc)


@app.post("/ocr/batch")
def ocr_batch(payload: BatchRequest):
    if not payload.serials:
        raise ApiError(400, "INVALID_REQUEST", "serials 不能为空")
    if payload.region is not None and len(payload.region) != 4:
        raise ApiError(400, "INVALID_REQUEST", "region 需要 [x, y, w, h]")
    try:
        task_ids = submit_batch(
            get_scheduler(),
            payload.serials,
            region=tuple(payload.region) if payload.region else None,
        )
    except RuntimeError as exc:
        if "队列已满" in str(exc):
            raise ApiError(503, "TASK_QUEUE_FULL", str(exc)) from exc
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    return {"status": "queued", "task_ids": task_ids}


@app.post("/tasks")
def create_task(payload: TaskRequest):
    scheduler = get_scheduler()
    try:
        if payload.type == "ocr_image":
            if not payload.image_path:
                raise ApiError(400, "INVALID_REQUEST", "ocr_image 需要 image_path")
            task_id = submit_ocr(scheduler, payload.image_path)
        elif payload.type == "device_ocr":
            if not payload.serial:
                raise ApiError(400, "INVALID_REQUEST", "device_ocr 需要 serial")
            task_id = submit_device_ocr(scheduler, payload.serial)
        else:
            raise ApiError(400, "INVALID_REQUEST", f"未知任务类型：{payload.type}")
    except RuntimeError as exc:
        if "队列已满" in str(exc):
            raise ApiError(503, "TASK_QUEUE_FULL", str(exc)) from exc
        raise ApiError(400, "INVALID_REQUEST", str(exc)) from exc
    return {"status": "queued", "task_id": task_id}


@app.get("/tasks/{task_id}")
def task_status(task_id: str):
    try:
        return get_scheduler().get(task_id)
    except KeyError as exc:
        raise ApiError(404, "INVALID_REQUEST", str(exc)) from exc


@app.get("/results/{task_id}")
def task_result(task_id: str):
    try:
        task = get_scheduler().get(task_id)
    except KeyError as exc:
        raise ApiError(404, "INVALID_REQUEST", str(exc)) from exc

    if task["status"] == "success":
        return task["result"]
    if task["status"] in ("queued", "running"):
        return JSONResponse(
            status_code=202,
            content={"status": task["status"], "task_id": task_id},
        )
    raise ApiError(409, "TASK_FAILED", task["error"] or f"任务状态：{task['status']}")


@app.post("/vision/find")
def vision_find(payload: VisionFindRequest):
    if payload.mode not in MODES:
        raise ApiError(400, "INVALID_REQUEST", f"未知匹配模式：{payload.mode}")
    if payload.region is not None and len(payload.region) != 4:
        raise ApiError(400, "INVALID_REQUEST", "region 需要 [x, y, w, h]")

    try:
        result = get_ocr_engine().predict(
            payload.image_path,
            region=tuple(payload.region) if payload.region else None,
        )
        matches = find_text(
            result["ocr"]["items"],
            payload.keyword,
            mode=payload.mode,
            ignore_case=payload.ignore_case,
            min_confidence=payload.min_confidence,
        )
    except Exception as exc:
        _raise_for(exc)
    return {"keyword": payload.keyword, "matches": matches}


def main() -> None:
    import uvicorn

    uvicorn.run("emulens.ocr_server:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()