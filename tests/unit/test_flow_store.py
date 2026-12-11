from __future__ import annotations

from pathlib import Path

import pytest

from emulens.flows import FlowError
from emulens.flows.store import list_flows, read_flow, write_flow

VALID = """name: demo
steps:
  - action: sleep
    seconds: 0
"""


@pytest.fixture(autouse=True)
def flows_dir(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path))
    return tmp_path


def test_write_flow_creates_and_validates(flows_dir: Path) -> None:
    result = write_flow("starwars/demo.yaml", VALID)

    assert result["name"] == "demo"
    assert result["steps"] == 1
    assert (flows_dir / "starwars" / "demo.yaml").read_text(encoding="utf-8") == VALID


def test_write_flow_rejects_unknown_action(flows_dir: Path) -> None:
    bad = "name: bad\nsteps:\n  - action: jump\n"

    with pytest.raises(FlowError, match="未知动作"):
        write_flow("bad.yaml", bad)

    assert not (flows_dir / "bad.yaml").exists()


def test_write_flow_rejects_invalid_yaml(flows_dir: Path) -> None:
    with pytest.raises(FlowError, match="YAML"):
        write_flow("bad.yaml", "name: [\n")


def test_write_flow_rejects_path_outside_flows_dir(flows_dir: Path) -> None:
    with pytest.raises(FlowError, match="flows"):
        write_flow("../escape.yaml", VALID)

    assert not (flows_dir.parent / "escape.yaml").exists()


def test_list_flows_returns_relative_yaml_paths(flows_dir: Path) -> None:
    (flows_dir / "a.yaml").write_text(VALID, encoding="utf-8")
    (flows_dir / "sub").mkdir()
    (flows_dir / "sub" / "b.yml").write_text(VALID, encoding="utf-8")
    (flows_dir / "note.txt").write_text("x", encoding="utf-8")

    assert list_flows() == ["a.yaml", "sub/b.yml"]


def test_list_flows_returns_empty_when_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EMULENS_FLOWS_DIR", str(tmp_path / "missing"))

    assert list_flows() == []


def test_read_flow_returns_content(flows_dir: Path) -> None:
    (flows_dir / "a.yaml").write_text(VALID, encoding="utf-8")

    assert read_flow("a.yaml") == VALID


def test_read_flow_missing_raises(flows_dir: Path) -> None:
    with pytest.raises(FlowError, match="不存在"):
        read_flow("missing.yaml")