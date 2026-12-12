"""Flow library: list, read and write validated YAML flows under one directory."""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from emulens.flows.runner import FlowError, _validate


def flows_dir() -> Path:
    return Path(os.environ.get("EMULENS_FLOWS_DIR", "flows")).expanduser().resolve()


def resolve_flow_path(path: str | Path) -> Path:
    root = flows_dir()
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.expanduser().resolve()
    if resolved != root and root not in resolved.parents:
        raise FlowError(f"流程路径必须位于 flows 目录内：{path}（{root}）")
    return resolved


def list_flows() -> list[str]:
    root = flows_dir()
    if not root.exists():
        return []
    return sorted(
        str(item.relative_to(root))
        for item in root.rglob("*")
        if item.is_file() and item.suffix in (".yaml", ".yml")
    )


def read_flow(path: str | Path) -> str:
    target = resolve_flow_path(path)
    try:
        return target.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FlowError(f"流程文件不存在：{path}") from exc


def write_flow(path: str | Path, content: str) -> dict[str, object]:
    if not content.strip():
        raise FlowError("流程内容不能为空")
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise FlowError(f"流程 YAML 解析失败：{exc}") from exc
    _validate(data)

    target = resolve_flow_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {
        "path": str(target),
        "name": data["name"],
        "steps": len(data["steps"]),
    }