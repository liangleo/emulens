from emulens.ocr.providers.base import OCRProvider, TextItem
from emulens.ocr.providers.paddleocr_provider import PaddleOCRProvider
from emulens.ocr.providers.remote_provider import RemoteProvider

_PROVIDERS: dict[str, type[OCRProvider]] = {
    "paddleocr": PaddleOCRProvider,
    "remote": RemoteProvider,
}


def create_provider(name: str) -> OCRProvider:
    try:
        factory = _PROVIDERS[name]
    except KeyError as exc:
        available = "、".join(sorted(_PROVIDERS))
        raise ValueError(f"未知 OCR Provider：{name}（可用：{available}）") from exc
    return factory()


__all__ = [
    "OCRProvider",
    "PaddleOCRProvider",
    "RemoteProvider",
    "TextItem",
    "create_provider",
]