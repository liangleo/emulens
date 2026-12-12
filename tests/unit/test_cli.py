from __future__ import annotations

import sys
from pathlib import Path

import pytest

import emulens.cli as cli_module


class FakeEngine:
    def __init__(self) -> None:
        self.regions: list[tuple[int, int, int, int] | None] = []

    def predict(self, image, device=None, region=None) -> dict:
        self.regions.append(region)
        return {"ocr": {"duration_ms": 1.0, "items": []}}


@pytest.fixture
def engine(monkeypatch) -> FakeEngine:
    fake = FakeEngine()
    monkeypatch.setattr(cli_module, "get_ocr_engine", lambda: fake)
    return fake


def test_cli_passes_region(engine, monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "a.png"
    image.write_bytes(b"png")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["emulens-ocr", "a.png", "--region", "0,0,10,10"]
    )

    cli_module.main()

    assert engine.regions == [(0, 0, 10, 10)]


def test_cli_rejects_bad_region(engine, monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "a.png"
    image.write_bytes(b"png")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["emulens-ocr", "a.png", "--region", "0,0,10"])

    with pytest.raises(SystemExit):
        cli_module.main()


def test_cli_writes_to_output_env(engine, monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "a.png"
    image.write_bytes(b"png")
    out = tmp_path / "out"
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(out))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["emulens-ocr", str(image)])

    cli_module.main()

    assert (out / "a_ocr.json").exists()
