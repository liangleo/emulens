from __future__ import annotations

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