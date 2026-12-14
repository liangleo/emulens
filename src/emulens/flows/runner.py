"""Declarative YAML flow runner: wait, assert, tap, swipe and input steps."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from emulens.adb_capture import _safe_serial, capture_screenshot, get_screen_size
from emulens.adb_input import clear_text, keyevent, launch_app, swipe, tap, type_text
from emulens.config import output_dir as default_output_dir
from emulens.flows.screen_cache import ScreenCache
from emulens.ocr import get_ocr_engine
from emulens.scheduler.scheduler import TaskCancelled, raise_if_cancelled
from emulens.vision.template import match_template, validate_threshold
from emulens.vision.text_locator import MODES, find_text, item_center

ACTIONS = frozenset(
    {
        "wait_text",
        "wait_gone",
        "assert_text",
        "tap_text",
        "tap",
        "tap_any",
        "swipe",
        "type_text",
        "keyevent",
        "screenshot",
        "sleep",
        "flow",
        "repeat",
        "launch_app",
        "clear_text",
        "wait_image",
        "tap_image",
    }
)
_VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class FlowError(RuntimeError):
    """Raised when a flow is invalid or a step fails."""


def load_flow(path: str | Path) -> dict[str, Any]:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FlowError(f"流程文件不存在：{path}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise FlowError(f"流程 YAML 解析失败：{exc}") from exc
    _validate(data)
    return data


def _validate(data: Any) -> None:
    if not isinstance(data, dict):
        raise FlowError("流程文件必须是 YAML 映射")
    if not data.get("name"):
        raise FlowError("流程缺少 name")
    resolution = data.get("resolution", [720, 1280])
    if (
        not isinstance(resolution, (list, tuple))
        or len(resolution) != 2
        or any(not isinstance(value, int) or value <= 0 for value in resolution)
    ):
        raise FlowError("resolution 需要 [width, height] 两个正整数")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise FlowError("流程缺少非空 steps")
    screens = data.get("screens")
    if screens is not None:
        if not isinstance(screens, dict):
            raise FlowError("screens 必须是映射")
        directory = screens.get("dir", "screens")
        if not isinstance(directory, str) or not directory:
            raise FlowError("screens.dir 必须是非空字符串")
        for key in ("match_distance", "band_distance"):
            if key not in screens:
                continue
            value = screens[key]
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 64
            ):
                raise FlowError(f"screens.{key} 需要 0..64 的整数")
    _validate_steps(steps)


def _validate_steps(steps: list[Any]) -> None:
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict) or "action" not in step:
            raise FlowError(f"第 {index} 步缺少 action")
        if step["action"] not in ACTIONS:
            raise FlowError(f"第 {index} 步未知动作：{step['action']}")
        if step["action"] == "repeat":
            nested = step.get("steps")
            if not isinstance(nested, list) or not nested:
                raise FlowError(f"第 {index} 步 repeat 缺少非空 steps")
            _validate_steps(nested)


def _substitute(value: Any, variables: dict[str, str]) -> Any:
    if isinstance(value, str):

        def repl(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in variables:
                raise FlowError(f"未定义变量：{key}")
            return str(variables[key])

        return _VAR_RE.sub(repl, value)
    if isinstance(value, list):
        return [_substitute(item, variables) for item in value]
    if isinstance(value, dict):
        return {key: _substitute(item, variables) for key, item in value.items()}
    return value


def run_flow(
    flow: str | Path | dict[str, Any],
    *,
    serial: str | None = None,
    variables: dict[str, str] | None = None,
    output_dir: str | Path | None = None,
    _seen: set[Path] | None = None,
) -> dict[str, Any]:
    """Execute a flow dict or YAML file and return its report."""
    is_file = isinstance(flow, (str, Path))
    data = load_flow(flow) if is_file else flow
    _validate(data)

    base_dir = Path(flow).resolve().parent if is_file else Path.cwd()
    seen = set(_seen or ())
    if is_file:
        resolved_path = Path(flow).resolve()
        if resolved_path in seen:
            raise FlowError(f"流程循环引用：{flow}")
        seen.add(resolved_path)

    resolved_serial = serial or data.get("serial")
    if not resolved_serial:
        raise FlowError("未指定 serial：请传入 serial 参数或在流程中配置 serial")

    all_vars = {"serial": resolved_serial, **(variables or {})}
    name = str(data["name"])
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    output = Path(output_dir) if output_dir is not None else default_output_dir() / "flows"
    output.mkdir(parents=True, exist_ok=True)

    defaults = data.get("defaults") or {}
    resolution = data.get("resolution", [720, 1280])
    ctx: dict[str, Any] = {
        "serial": resolved_serial,
        "safe_serial": _safe_serial(resolved_serial),
        "output": output,
        "safe_name": safe_name,
        "timeout": float(defaults.get("timeout", 15)),
        "interval": float(defaults.get("interval", 1.0)),
        "index": 0,
        "base_dir": base_dir,
        "variables": all_vars,
        "seen": seen,
        "base_resolution": (resolution[0], resolution[1]),
        "scales": None,
    }
    try:
        ctx["screen_cache"] = ScreenCache.from_config(data.get("screens"), base_dir)
    except ValueError as exc:
        raise FlowError(f"screens 配置错误：{exc}") from exc

    report: dict[str, Any] = {
        "name": name,
        "serial": resolved_serial,
        "status": "running",
        "started_at": _now(),
        "finished_at": None,
        "steps": [],
        "error": None,
    }

    for index, raw_step in enumerate(data["steps"], 1):
        action = str(raw_step.get("action", "unknown"))
        ctx["index"] = index
        started = time.perf_counter()
        try:
            raise_if_cancelled()
            step = _substitute(raw_step, all_vars)
            action = step["action"]
            detail = _HANDLERS[action](step, ctx)
        except TaskCancelled:
            report["steps"].append(_record(index, action, "cancelled", started))
            report["error"] = f"第 {index} 步（{action}）已取消"
            report["status"] = "cancelled"
            report["screen_cache"] = _screen_summary(ctx)
            _write_report(report, output, safe_name)
            raise
        except Exception as exc:
            if raw_step.get("optional"):
                report["steps"].append(
                    _record(index, action, "skipped", started, error=str(exc))
                )
                continue
            report["steps"].append(
                _record(index, action, "failed", started, error=str(exc))
            )
            _capture_failure(ctx, index)
            report["error"] = f"第 {index} 步（{action}）失败：{exc}"
            report["status"] = "failed"
            report["screen_cache"] = _screen_summary(ctx)
            _write_report(report, output, safe_name)
            raise FlowError(report["error"]) from exc
        report["steps"].append(_record(index, action, "success", started, detail=detail))

    report["status"] = "success"
    report["screen_cache"] = _screen_summary(ctx)
    _write_report(report, output, safe_name)
    return report


def _record(
    index: int,
    action: str,
    status: str,
    started: float,
    *,
    detail: Any = None,
    error: str | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "index": index,
        "action": action,
        "status": status,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    }
    if detail is not None:
        record["detail"] = detail
    if error is not None:
        record["error"] = error
    return record


def _write_report(report: dict[str, Any], output: Path, safe_name: str) -> None:
    report["finished_at"] = _now()
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = output / f"{safe_name}-{timestamp}.json"
    report["report_path"] = str(path)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _screen_summary(ctx: dict[str, Any]) -> dict[str, int] | None:
    cache = ctx.get("screen_cache")
    return cache.summary() if cache is not None else None


def _capture_failure(ctx: dict[str, Any], index: int) -> None:
    path = ctx["output"] / f"{ctx['safe_name']}-fail-{index}.png"
    try:
        capture_screenshot(ctx["serial"], path)
    except Exception:
        pass


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _require(step: dict[str, Any], key: str) -> Any:
    if key not in step:
        raise FlowError(f"{step['action']} 缺少参数：{key}")
    return step[key]


def _scale_point(ctx: dict[str, Any], x: int, y: int) -> tuple[int, int]:
    if ctx["scales"] is None:
        width, height = get_screen_size(ctx["serial"])
        base_width, base_height = ctx["base_resolution"]
        ctx["scales"] = (width / base_width, height / base_height)
    scale_x, scale_y = ctx["scales"]
    return int(x * scale_x), int(y * scale_y)


def _latest_capture(ctx: dict[str, Any]) -> Path:
    path = ctx["output"] / f".{ctx['safe_serial']}-latest.png"
    return capture_screenshot(ctx["serial"], path)


def _ocr_items(
    step: dict[str, Any], ctx: dict[str, Any], *, use_cache: bool = True
) -> tuple[list[dict[str, Any]], str | None]:
    region = step.get("region")
    if region is not None:
        if not isinstance(region, list) or len(region) != 4:
            raise FlowError("region 需要 [x, y, w, h]")
        region = tuple(region)

    image = _latest_capture(ctx)

    cache = ctx.get("screen_cache")
    if use_cache and cache is not None and step.get("cache", True) is not False:
        items, hit = cache.lookup(
            image,
            region=region,
            ocr_items=lambda reference: get_ocr_engine().predict(
                reference, device={"serial": ctx["serial"]}
            )["ocr"]["items"],
        )
        if hit is not None:
            return items, hit

    result = get_ocr_engine().predict(
        image,
        device={"serial": ctx["serial"]},
        region=region,
    )
    return result["ocr"]["items"], None


def _poll(
    step: dict[str, Any],
    ctx: dict[str, Any],
    *,
    expect: bool,
    label: str,
) -> list[dict[str, Any]]:
    keyword = _require(step, "keyword")
    mode = step.get("mode", "contains")
    if mode not in MODES:
        raise FlowError(f"未知匹配模式：{mode}")
    timeout = float(step.get("timeout", ctx["timeout"]))
    interval = float(step.get("interval", ctx["interval"]))
    deadline = time.monotonic() + timeout

    while True:
        raise_if_cancelled()
        items, hit = _ocr_items(step, ctx)
        matched = find_text(
            items,
            keyword,
            mode=mode,
            ignore_case=bool(step.get("ignore_case", False)),
            min_confidence=step.get("min_confidence"),
        )
        if bool(matched) == expect:
            return matched, hit
        if time.monotonic() >= deadline:
            raise FlowError(f"{label}：{keyword}")
        time.sleep(interval)


def _with_hit(detail: dict[str, Any], hit: str | None) -> dict[str, Any]:
    if hit is not None:
        detail["cache_hit"] = hit
    return detail


def _handle_wait_text(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    matched, hit = _poll(step, ctx, expect=True, label="等待超时")
    return _with_hit({"matched": len(matched)}, hit)


def _handle_wait_gone(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    _, hit = _poll(step, ctx, expect=False, label="等待消失超时")
    return _with_hit({"matched": 0}, hit)


def _handle_assert_text(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    matched, hit = _poll(step, ctx, expect=True, label="断言失败")
    return _with_hit({"matched": len(matched)}, hit)


def _handle_tap_text(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    matched, hit = _poll(step, ctx, expect=True, label="等待超时")
    for match in matched:
        center = item_center(match)
        if center:
            x, y = center
            tap(ctx["serial"], x, y)
            return _with_hit({"text": match["text"], "x": x, "y": y}, hit)
    raise FlowError(f"匹配文本缺少坐标：{step['keyword']}")


def _handle_tap(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    when_text = step.get("when_text")
    if when_text:
        items, _ = _ocr_items(step, ctx, use_cache=False)
        if not find_text(items, str(when_text)):
            return {"skipped": True, "reason": f"未出现：{when_text}"}

    x, y = _scale_point(ctx, int(_require(step, "x")), int(_require(step, "y")))
    tap(ctx["serial"], x, y)
    return {"x": x, "y": y}


def _handle_tap_any(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    conditions = step.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        raise FlowError("tap_any 缺少非空 conditions")

    items, _ = _ocr_items(step, ctx, use_cache=False)
    for index, condition in enumerate(conditions, 1):
        if not isinstance(condition, dict):
            raise FlowError(f"tap_any 第 {index} 个条件必须是映射")
        keyword = condition.get("when_text")
        if not keyword:
            raise FlowError(f"tap_any 第 {index} 个条件缺少 when_text")

        candidates = items
        region = condition.get("region")
        if region is not None:
            if not isinstance(region, list) or len(region) != 4:
                raise FlowError(f"tap_any 第 {index} 个条件 region 需要 [x, y, w, h]")
            rx, ry, rw, rh = (int(value) for value in region)
            candidates = [
                item
                for item in items
                if (center := item_center(item)) is not None
                and rx <= center[0] < rx + rw
                and ry <= center[1] < ry + rh
            ]

        matched = find_text(
            candidates,
            str(keyword),
            mode=condition.get("mode", "contains"),
            ignore_case=bool(condition.get("ignore_case", False)),
            min_confidence=condition.get("min_confidence"),
        )
        if not matched:
            continue

        if "x" not in condition or "y" not in condition:
            raise FlowError(f"tap_any 第 {index} 个条件缺少 x/y")
        x, y = _scale_point(ctx, int(condition["x"]), int(condition["y"]))
        tap(ctx["serial"], x, y)
        return {
            "when_text": str(keyword),
            "matched": matched[0].get("text"),
            "condition": index,
            "x": x,
            "y": y,
        }

    return {"skipped": True, "reason": "未匹配任何条件"}


def _handle_swipe(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    start = _require(step, "from")
    end = _require(step, "to")
    if len(start) != 2 or len(end) != 2:
        raise FlowError("swipe 的 from/to 需要 [x, y]")
    x1, y1 = _scale_point(ctx, int(start[0]), int(start[1]))
    x2, y2 = _scale_point(ctx, int(end[0]), int(end[1]))
    duration = int(step.get("duration_ms", 300))
    swipe(ctx["serial"], x1, y1, x2, y2, duration_ms=duration)
    return {
        "from": [x1, y1],
        "to": [x2, y2],
        "duration_ms": duration,
    }


def _handle_type_text(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    text = str(_require(step, "text"))
    type_text(ctx["serial"], text)
    return {"text": text}


def _handle_keyevent(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    key = _require(step, "key")
    keyevent(ctx["serial"], key)
    return {"key": str(key)}


def _handle_screenshot(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    target = step.get("path") or ctx["output"] / f"{ctx['safe_name']}-{ctx['index']}.png"
    path = capture_screenshot(ctx["serial"], target)
    return {"path": str(path)}


def _handle_sleep(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    seconds = float(_require(step, "seconds"))
    time.sleep(seconds)
    return {"seconds": seconds}


def _handle_launch_app(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    package = str(_require(step, "package"))
    launch_app(ctx["serial"], package)
    return {"package": package}


def _handle_clear_text(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    count = int(step.get("count", 32))
    clear_text(ctx["serial"], count=count)
    return {"count": count}


def _template_file(step: dict[str, Any], ctx: dict[str, Any]) -> Path:
    value = str(_require(step, "template"))
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = ctx["base_dir"] / path
    template = path.resolve()
    if not template.is_file():
        raise FlowError(f"模板不存在：{template}")
    if template.suffix.lower() != ".png":
        raise FlowError(f"模板必须是 PNG：{template}")
    return template


def _poll_image(
    step: dict[str, Any], ctx: dict[str, Any], *, tap_it: bool
) -> dict[str, Any]:
    template = _template_file(step, ctx)
    threshold = float(step.get("threshold", 0.8))
    validate_threshold(threshold)
    timeout = float(step.get("timeout", ctx["timeout"]))
    interval = float(step.get("interval", ctx["interval"]))
    deadline = time.monotonic() + timeout

    while True:
        raise_if_cancelled()
        screenshot = _latest_capture(ctx)
        match = match_template(screenshot, template, threshold)
        if match is not None:
            detail = {
                "template": str(template),
                "confidence": match["confidence"],
                "bbox": match["bbox"],
                "center": match["center"],
                "screenshot": str(screenshot),
            }
            if tap_it:
                x, y = match["center"]
                tap(ctx["serial"], x, y)
                detail.update(x=x, y=y)
            return detail
        if time.monotonic() >= deadline:
            raise FlowError(f"等待图片超时：{template}")
        time.sleep(interval)


def _handle_wait_image(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    return _poll_image(step, ctx, tap_it=False)


def _handle_tap_image(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    return _poll_image(step, ctx, tap_it=True)


def _handle_repeat(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    times = int(_require(step, "times"))
    if times < 1:
        raise FlowError("repeat.times 必须 >= 1")
    interval = float(step.get("interval", 0))
    while_text = step.get("while_text")
    while_gone_text = step.get("while_gone_text")
    nested = step["steps"]
    ran = 0
    skipped = 0
    for index in range(times):
        raise_if_cancelled()
        if while_text or while_gone_text:
            items, _ = _ocr_items(step, ctx, use_cache=False)
            if while_text and not find_text(items, str(while_text)):
                break
            if while_gone_text and find_text(items, str(while_gone_text)):
                break
        for nested_step in nested:
            raise_if_cancelled()
            try:
                _HANDLERS[nested_step["action"]](nested_step, ctx)
            except TaskCancelled:
                raise
            except Exception:
                if not nested_step.get("optional"):
                    raise
                skipped += 1
        ran += 1
        if interval and index < times - 1:
            time.sleep(interval)
    return {"times": times, "steps": len(nested), "ran": ran, "skipped": skipped}


def _handle_flow(step: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    path = Path(str(_require(step, "path")))
    if not path.is_absolute():
        path = ctx["base_dir"] / path

    child_vars = dict(ctx["variables"])
    extra = step.get("variables") or {}
    if not isinstance(extra, dict):
        raise FlowError("flow.variables 必须是映射")
    child_vars.update({str(key): str(value) for key, value in extra.items()})

    child = run_flow(
        path,
        serial=ctx["serial"],
        variables=child_vars,
        output_dir=ctx["output"],
        _seen=ctx["seen"],
    )
    return {
        "path": str(path),
        "status": child["status"],
        "report_path": child["report_path"],
        "steps": len(child["steps"]),
    }


_HANDLERS = {
    "wait_text": _handle_wait_text,
    "wait_gone": _handle_wait_gone,
    "assert_text": _handle_assert_text,
    "tap_text": _handle_tap_text,
    "tap": _handle_tap,
    "tap_any": _handle_tap_any,
    "swipe": _handle_swipe,
    "type_text": _handle_type_text,
    "keyevent": _handle_keyevent,
    "screenshot": _handle_screenshot,
    "sleep": _handle_sleep,
    "flow": _handle_flow,
    "repeat": _handle_repeat,
    "launch_app": _handle_launch_app,
    "clear_text": _handle_clear_text,
    "wait_image": _handle_wait_image,
    "tap_image": _handle_tap_image,
}