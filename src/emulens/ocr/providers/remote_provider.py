"""OCR provider that delegates to a running emulens-server over HTTP."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from emulens.ocr.providers.base import TextItem

DEFAULT_URL = "http://127.0.0.1:8000"


class RemoteProvider:
    """Forwards images to `POST /ocr`, so several processes share one PaddleOCR."""

    name = "remote"

    def __init__(self, base_url: str | None = None, timeout: float = 60.0) -> None:
        env_url = base_url or os.environ.get("EMULENS_OCR_URL", DEFAULT_URL)
        self.base_url = env_url.rstrip("/")
        self.timeout = timeout

    @property
    def initialized(self) -> bool:
        return True

    def initialize(self) -> None:
        """远端服务自行管理模型，客户端无需预热。"""

    def recognize(self, image_path: Path) -> list[TextItem]:
        path = Path(image_path)
        body, content_type = _multipart(path.read_bytes(), path.name)
        request = urllib.request.Request(
            f"{self.base_url}/ocr",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise RuntimeError(
                f"远程 OCR 失败（HTTP {exc.code}）：{detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"无法连接远程 OCR 服务 {self.base_url}：{exc.reason}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"远程 OCR 返回无法解析：{exc}") from exc

        try:
            raw_items = payload["ocr"]["items"]
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"远程 OCR 返回缺少 ocr.items：{payload!r}") from exc
        return [
            TextItem(
                text=str(item.get("text", "")),
                confidence=item.get("confidence"),
                bbox=item.get("bbox"),
            )
            for item in raw_items
        ]


def _multipart(data: bytes, filename: str) -> tuple[bytes, str]:
    boundary = f"----emulens{uuid.uuid4().hex}"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + data + tail, f"multipart/form-data; boundary={boundary}"