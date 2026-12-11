from emulens.ocr.providers.base import OCRProvider, TextItem
from emulens.ocr.providers.paddleocr_provider import PaddleOCRProvider

_PROVIDERS: dict[str, type[PaddleOCRProvider]] = {"paddleocr": PaddleOCRProvider}


def create_provider(name: str) -> OCRProvider:
    try:
        factory = _PROVIDERS[name]
    except KeyError as exc:
        available = "、".join(sorted(_PROVIDERS))
        raise ValueError(f"未知 OCR Provider：{name}（可用：{available}）") from exc
    return factory()


__all__ = ["OCRProvider", "PaddleOCRProvider", "TextItem", "create_provider"]