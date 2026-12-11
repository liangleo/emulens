"""FastAPI endpoints for local OCR and ADB screenshot recognition."""

from __future__ import annotations

import tempfile
from pathlib import Path

import uvicorn
from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from emulens.adb_capture import capture_screenshot, get_device_info, list_devices
from emulens.ocr import get_ocr_engine

app = FastAPI(
    title="PaddleOCR Emulator Service",
    version="0.1.0",
    description="Local OCR service for Android emulator automation",
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "paddleocr-emulator"}


@app.get("/devices")
def devices():
    try:
        return {"devices": list_devices()}
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/devices/{serial}")
def device_info(serial: str):
    try:
        return get_device_info(serial)
    except RuntimeError as exc:
        message = str(exc)
        if any(marker in message for marker in ("未连接", "未授权", "offline", "not found")):
            raise HTTPException(status_code=404, detail=message) from exc
        raise HTTPException(status_code=500, detail=message) from exc


@app.post("/ocr")
async def ocr_upload(file: UploadFile = File(...)):
    suffix = Path(file.filename or "upload.png").suffix or ".png"
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传文件为空")
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
            temp.write(content)
            temp_path = Path(temp.name)
        try:
            return get_ocr_engine().predict(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/ocr/capture")
def ocr_capture(serial: str = Query(..., description="ADB serial，例如 emulator-5554")):
    target = Path("output") / f"{serial.replace(':', '_')}_capture.png"
    try:
        image_path = capture_screenshot(serial, target)
        return get_ocr_engine().predict(image_path, device={"serial": serial})
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def main() -> None:
    uvicorn.run("emulens.ocr_server:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
