from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class TextItem:
    text: str
    confidence: float | None = None
    bbox: list[list[float]] | None = None


class OCRProvider(Protocol):
    name: str

    @property
    def initialized(self) -> bool: ...

    def initialize(self) -> None: ...

    def recognize(self, image_path: Path) -> list[TextItem]: ...