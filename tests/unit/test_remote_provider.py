from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from emulens.ocr.providers import create_provider
from emulens.ocr.providers.base import TextItem
from emulens.ocr.providers.remote_provider import RemoteProvider


def _fake_urlopen(monkeypatch, payload: dict, captured: dict) -> None:
    def urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        captured["url"] = request.full_url
        captured["body"] = request.data
        captured["timeout"] = timeout
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


def test_provider_posts_image_and_maps_items(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "screen.png"
    image.write_bytes(b"\x89PNG-fake")
    payload = {
        "ocr": {
            "items": [
                {"text": "开始游戏", "confidence": 0.98, "bbox": [[1, 2], [3, 2], [3, 4], [1, 4]]},
                {"text": "设置", "confidence": None, "bbox": None},
            ]
        }
    }
    captured: dict = {}
    _fake_urlopen(monkeypatch, payload, captured)

    items = RemoteProvider("http://127.0.0.1:8123").recognize(image)

    assert captured["url"] == "http://127.0.0.1:8123/ocr"
    assert b"\x89PNG-fake" in captured["body"]
    assert b'name="file"' in captured["body"]
    assert items == [
        TextItem(text="开始游戏", confidence=0.98, bbox=[[1, 2], [3, 2], [3, 4], [1, 4]]),
        TextItem(text="设置", confidence=None, bbox=None),
    ]


def test_remote_is_registered_as_provider(monkeypatch) -> None:
    monkeypatch.setenv("EMULENS_OCR_URL", "http://example.test:9000/")
    provider = create_provider("remote")

    assert isinstance(provider, RemoteProvider)
    assert provider.base_url == "http://example.test:9000"
    assert provider.initialized is True


def test_http_error_reports_status_and_detail(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "screen.png"
    image.write_bytes(b"x")
    error = urllib.error.HTTPError(
        "http://127.0.0.1:8000/ocr",
        500,
        "error",
        {},
        io.BytesIO(b'{"detail": "boom"}'),
    )

    def urlopen(request, timeout):
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)

    with pytest.raises(RuntimeError, match="远程 OCR 失败（HTTP 500）.*boom"):
        RemoteProvider("http://127.0.0.1:8000").recognize(image)


def test_unreachable_service_reports_base_url(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "screen.png"
    image.write_bytes(b"x")

    def urlopen(request, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)

    with pytest.raises(RuntimeError, match="无法连接远程 OCR 服务 http://127.0.0.1:8000"):
        RemoteProvider("http://127.0.0.1:8000").recognize(image)