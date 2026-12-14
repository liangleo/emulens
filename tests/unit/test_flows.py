from __future__ import annotations

import hashlib
import json
import shutil
import threading
from pathlib import Path

import cv2
import numpy as np
import pytest

import emulens.flows.runner as runner_module
from emulens.flows import FlowError, load_flow, run_flow

PNG = Path("shot.png")


class FakeEngine:
    def __init__(self, pages: list[list[dict]]) -> None:
        self.pages = pages
        self.calls = 0
        self.regions: list = []

    def predict(self, image, *, device=None, region=None) -> dict:
        self.regions.append(region)
        items = self.pages[min(self.calls, len(self.pages) - 1)]
        self.calls += 1
        return {"ocr": {"items": items}}


def _item(text: str, center: list[int] | None = None) -> dict:
    return {
        "text": text,
        "confidence": 0.99,
        "bbox": None,
        "center": center or [5, 5],
    }


@pytest.fixture
def stubs(monkeypatch, tmp_path: Path) -> dict:
    calls: dict = {
        "tapped": [],
        "swiped": [],
        "typed": [],
        "keys": [],
        "captured": [],
        "launched": [],
        "cleared": [],
    }

    monkeypatch.setattr(
        runner_module,
        "capture_screenshot",
        lambda serial, output, timeout=30: calls["captured"].append(str(output))
        or Path(output),
    )
    monkeypatch.setattr(
        runner_module,
        "tap",
        lambda serial, x, y: calls["tapped"].append((serial, x, y)),
    )
    monkeypatch.setattr(
        runner_module,
        "swipe",
        lambda serial, x1, y1, x2, y2, **kwargs: calls["swiped"].append(
            (x1, y1, x2, y2)
        ),
    )
    monkeypatch.setattr(
        runner_module, "type_text", lambda serial, text: calls["typed"].append(text)
    )
    monkeypatch.setattr(
        runner_module, "keyevent", lambda serial, key: calls["keys"].append(key)
    )
    monkeypatch.setattr(
        runner_module, "launch_app", lambda serial, package: calls["launched"].append(package)
    )
    monkeypatch.setattr(
        runner_module,
        "clear_text",
        lambda serial, count=32: calls["cleared"].append(count),
    )
    monkeypatch.setattr(runner_module, "get_screen_size", lambda serial: (720, 1280))
    monkeypatch.setattr(runner_module.time, "sleep", lambda seconds: None)
    calls["output_dir"] = tmp_path
    return calls


def _use_engine(monkeypatch, pages: list[list[dict]]) -> FakeEngine:
    engine = FakeEngine(pages)
    monkeypatch.setattr(runner_module, "get_ocr_engine", lambda: engine)
    return engine


def test_run_flow_executes_steps_and_writes_report(stubs) -> None:
    flow = {
        "name": "demo",
        "steps": [
            {"action": "tap", "x": 1, "y": 2},
            {"action": "sleep", "seconds": 0},
        ],
    }

    report = run_flow(flow, serial="emulator-5554", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert [step["action"] for step in report["steps"]] == ["tap", "sleep"]
    assert stubs["tapped"] == [("emulator-5554", 1, 2)]
    assert Path(report["report_path"]).exists()
    assert json.loads(Path(report["report_path"]).read_text())["status"] == "success"


def test_variables_are_substituted_in_step_params(stubs) -> None:
    flow = {
        "name": "vars",
        "serial": "{serial}",
        "steps": [{"action": "type_text", "text": "user-{user}"}],
    }

    run_flow(
        flow,
        serial="emulator-5554",
        variables={"user": "42"},
        output_dir=stubs["output_dir"],
    )

    assert stubs["typed"] == ["user-42"]


def test_unknown_variable_raises(stubs) -> None:
    flow = {"name": "vars", "steps": [{"action": "type_text", "text": "{nope}"}]}

    with pytest.raises(FlowError, match="未定义变量"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_unknown_action_is_rejected(stubs) -> None:
    flow = {"name": "bad", "steps": [{"action": "jump"}]}

    with pytest.raises(FlowError, match="未知动作"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_missing_serial_raises(stubs) -> None:
    flow = {"name": "noserial", "steps": [{"action": "sleep", "seconds": 0}]}

    with pytest.raises(FlowError, match="serial"):
        run_flow(flow, output_dir=stubs["output_dir"])


def test_wait_text_succeeds_after_polling(monkeypatch, stubs) -> None:
    engine = _use_engine(monkeypatch, [[], [_item("开始游戏")]])
    flow = {
        "name": "wait",
        "steps": [
            {"action": "wait_text", "keyword": "开始游戏", "timeout": 1, "interval": 0}
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert engine.calls == 2


def test_wait_text_times_out(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "timeout",
        "steps": [{"action": "wait_text", "keyword": "开始游戏", "timeout": 0}],
    }

    with pytest.raises(FlowError, match="超时"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_wait_gone_polls_until_keyword_disappears(monkeypatch, stubs) -> None:
    engine = _use_engine(monkeypatch, [[_item("加载中")], []])
    flow = {
        "name": "gone",
        "steps": [{"action": "wait_gone", "keyword": "加载中", "timeout": 1}],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert engine.calls == 2


def test_assert_text_reports_assertion_failure(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "assert",
        "steps": [{"action": "assert_text", "keyword": "主界面", "timeout": 0}],
    }

    with pytest.raises(FlowError, match="断言失败"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_tap_text_taps_match_center(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("任务", [96, 1256])]])
    flow = {
        "name": "taptext",
        "steps": [{"action": "tap_text", "keyword": "任务", "timeout": 1}],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert stubs["tapped"] == [("s", 96, 1256)]


def test_region_is_passed_to_ocr(monkeypatch, stubs) -> None:
    engine = _use_engine(monkeypatch, [[_item("确定")]])
    flow = {
        "name": "region",
        "steps": [
            {
                "action": "wait_text",
                "keyword": "确定",
                "region": [0, 100, 720, 200],
                "timeout": 1,
            }
        ],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert engine.regions[0] == (0, 100, 720, 200)


def test_failed_step_writes_report_and_stops(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("x")]])

    def boom(serial, x, y):
        raise RuntimeError("adb boom")

    monkeypatch.setattr(runner_module, "tap", boom)
    flow = {
        "name": "fails",
        "steps": [
            {"action": "tap", "x": 1, "y": 2},
            {"action": "sleep", "seconds": 0},
        ],
    }

    with pytest.raises(FlowError, match="第 1 步"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    reports = list(Path(stubs["output_dir"]).glob("fails-*.json"))
    assert len(reports) == 1
    report = json.loads(reports[0].read_text())
    assert report["status"] == "failed"
    assert report["error"].startswith("第 1 步")
    assert any("fail" in name for name in stubs["captured"])


def test_example_flows_are_valid() -> None:
    base = Path(__file__).parents[2] / "examples" / "flows"

    demo = load_flow(base / "demo.yaml")
    suite = load_flow(base / "example-suite.yaml")

    assert demo["name"] == "demo"
    assert demo["steps"][0]["action"] == "wait_text"
    assert suite["steps"][0]["path"] == "demo.yaml"
    assert (base / "demo.yaml").exists()


def test_flow_step_runs_subflow(monkeypatch, stubs, tmp_path: Path) -> None:
    child = tmp_path / "child.yaml"
    child.write_text(
        "name: child\nsteps:\n  - action: tap\n    x: 7\n    y: 8\n",
        encoding="utf-8",
    )
    parent = {
        "name": "parent",
        "steps": [{"action": "flow", "path": str(child)}],
    }

    report = run_flow(parent, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert stubs["tapped"] == [("s", 7, 8)]
    detail = report["steps"][0]["detail"]
    assert detail["status"] == "success"
    assert Path(detail["report_path"]).exists()


def test_flow_step_resolves_relative_to_parent(stubs, tmp_path: Path) -> None:
    (tmp_path / "child.yaml").write_text(
        "name: child\nsteps:\n  - action: tap\n    x: 1\n    y: 2\n",
        encoding="utf-8",
    )
    parent = tmp_path / "parent.yaml"
    parent.write_text(
        "name: parent\nsteps:\n  - action: flow\n    path: child.yaml\n",
        encoding="utf-8",
    )

    report = run_flow(parent, serial="s", output_dir=tmp_path / "out")

    assert report["status"] == "success"
    assert stubs["tapped"] == [("s", 1, 2)]


def test_flow_step_passes_variables_to_child(stubs, tmp_path: Path) -> None:
    (tmp_path / "child.yaml").write_text(
        "name: child\nsteps:\n  - action: type_text\n    text: \"{who}\"\n",
        encoding="utf-8",
    )
    parent = {
        "name": "parent",
        "steps": [
            {
                "action": "flow",
                "path": str(tmp_path / "child.yaml"),
                "variables": {"who": "alice"},
            }
        ],
    }

    run_flow(parent, serial="s", output_dir=stubs["output_dir"])

    assert stubs["typed"] == ["alice"]


def test_flow_cycle_is_rejected(stubs, tmp_path: Path) -> None:
    loop = tmp_path / "loop.yaml"
    loop.write_text(
        "name: loop\nsteps:\n  - action: flow\n    path: loop.yaml\n",
        encoding="utf-8",
    )

    with pytest.raises(FlowError, match="循环"):
        run_flow(loop, serial="s", output_dir=stubs["output_dir"])


def test_repeat_runs_nested_steps(stubs) -> None:
    flow = {
        "name": "repeat",
        "steps": [
            {
                "action": "repeat",
                "times": 3,
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 1, 2)] * 3
    assert report["steps"][0]["detail"]["times"] == 3


def test_repeat_interval_sleeps_between_iterations(monkeypatch, stubs) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(runner_module.time, "sleep", lambda s: sleeps.append(s))
    flow = {
        "name": "repeat-interval",
        "steps": [
            {
                "action": "repeat",
                "times": 3,
                "interval": 0.5,
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert sleeps == [0.5, 0.5]


def test_repeat_requires_steps(stubs) -> None:
    flow = {"name": "bad", "steps": [{"action": "repeat", "times": 2}]}

    with pytest.raises(FlowError, match="repeat"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_launch_app_and_clear_text_steps(stubs) -> None:
    flow = {
        "name": "launch",
        "steps": [
            {"action": "launch_app", "package": "cn.xkfk.games.starwars"},
            {"action": "clear_text", "count": 2},
        ],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["launched"] == ["cn.xkfk.games.starwars"]
    assert stubs["cleared"] == [2]


def test_tap_scales_to_device_resolution(monkeypatch, stubs) -> None:
    monkeypatch.setattr(runner_module, "get_screen_size", lambda serial: (1080, 1920))
    flow = {"name": "scale", "steps": [{"action": "tap", "x": 360, "y": 640}]}

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 540, 960)]


def test_custom_resolution_is_not_scaled(monkeypatch, stubs) -> None:
    monkeypatch.setattr(runner_module, "get_screen_size", lambda serial: (1080, 1920))
    flow = {
        "name": "custom",
        "resolution": [1080, 1920],
        "steps": [{"action": "tap", "x": 540, "y": 960}],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 540, 960)]


def test_swipe_scales_to_device_resolution(monkeypatch, stubs) -> None:
    monkeypatch.setattr(runner_module, "get_screen_size", lambda serial: (1080, 1920))
    flow = {
        "name": "swipe-scale",
        "steps": [
            {
                "action": "swipe",
                "from": [300, 500],
                "to": [550, 500],
                "duration_ms": 40,
            }
        ],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["swiped"] == [(450, 750, 825, 750)]


def test_tap_text_centers_are_not_scaled(monkeypatch, stubs) -> None:
    monkeypatch.setattr(runner_module, "get_screen_size", lambda serial: (1080, 1920))
    _use_engine(monkeypatch, [[_item("任务", [540, 960])]])
    flow = {
        "name": "taptext-scale",
        "steps": [{"action": "tap_text", "keyword": "任务", "timeout": 1}],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 540, 960)]


def test_invalid_resolution_is_rejected(stubs) -> None:
    flow = {
        "name": "bad-resolution",
        "resolution": [720],
        "steps": [{"action": "tap", "x": 1, "y": 2}],
    }

    with pytest.raises(FlowError, match="resolution"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_tap_with_when_text_clicks_when_visible(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("实名认证")]])
    flow = {
        "name": "conditional",
        "steps": [{"action": "tap", "x": 1, "y": 2, "when_text": "实名认证"}],
    }

    run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 1, 2)]


def test_tap_with_when_text_skips_when_absent(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "conditional-skip",
        "steps": [{"action": "tap", "x": 1, "y": 2, "when_text": "实名认证"}],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == []
    assert report["steps"][0]["detail"]["skipped"] is True


def test_optional_step_failure_is_skipped(monkeypatch, stubs) -> None:
    def boom(serial, x, y):
        raise RuntimeError("adb boom")

    monkeypatch.setattr(runner_module, "tap", boom)
    flow = {
        "name": "optional",
        "steps": [
            {"action": "tap", "x": 1, "y": 2, "optional": True},
            {"action": "sleep", "seconds": 0},
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert report["steps"][0]["status"] == "skipped"
    assert "adb boom" in report["steps"][0]["error"]
    assert report["steps"][1]["status"] == "success"


def test_optional_step_skips_undefined_variables(stubs) -> None:
    flow = {
        "name": "optional-var",
        "steps": [
            {
                "action": "type_text",
                "text": "{missing}",
                "optional": True,
            },
            {"action": "sleep", "seconds": 0},
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert report["steps"][0]["status"] == "skipped"
    assert "未定义变量" in report["steps"][0]["error"]


def test_repeat_while_text_stops_when_text_absent(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "repeat-while",
        "steps": [
            {
                "action": "repeat",
                "times": 5,
                "while_text": "解锁武器炮倍",
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == []
    assert report["steps"][0]["detail"]["ran"] == 0


def test_repeat_while_text_runs_until_text_gone(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("解锁武器炮倍")], []])
    flow = {
        "name": "repeat-while-2",
        "steps": [
            {
                "action": "repeat",
                "times": 5,
                "while_text": "解锁武器炮倍",
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 1, 2)]
    assert report["steps"][0]["detail"]["ran"] == 1


def test_load_flow_reads_yaml_file(tmp_path: Path) -> None:
    flow_file = tmp_path / "flow.yaml"
    flow_file.write_text(
        "name: fromfile\nsteps:\n  - action: sleep\n    seconds: 0\n",
        encoding="utf-8",
    )

    assert load_flow(flow_file)["name"] == "fromfile"
    assert run_flow(
        flow_file, serial="s", output_dir=tmp_path / "out"
    )["status"] == "success"


def test_cli_prints_report(monkeypatch, capsys) -> None:

    import emulens.flows.cli as cli_module

    monkeypatch.setattr(
        cli_module,
        "run_flow",
        lambda *args, **kwargs: {
            "status": "success",
            "steps": [
                {
                    "index": 1,
                    "action": "tap",
                    "status": "success",
                    "duration_ms": 1.0,
                }
            ],
            "report_path": "report.json",
        },
    )
    monkeypatch.setattr("sys.argv", ["emulens-flow", "f.yaml", "--serial", "s"])

    cli_module.main()

    out = capsys.readouterr().out
    assert "tap" in out
    assert "report.json" in out


def test_cli_exits_nonzero_on_failure(monkeypatch) -> None:
    import emulens.flows.cli as cli_module

    monkeypatch.setattr(
        cli_module,
        "run_flow",
        lambda *args, **kwargs: {
            "status": "failed",
            "steps": [],
            "error": "第 1 步（tap）失败：boom",
            "report_path": "report.json",
        },
    )
    monkeypatch.setattr("sys.argv", ["emulens-flow", "f.yaml", "--serial", "s"])

    with pytest.raises(SystemExit) as exc:
        cli_module.main()

    assert exc.value.code == 1

def test_screens_config_is_validated(tmp_path: Path) -> None:
    base = {"name": "x", "steps": [{"action": "sleep", "seconds": 0}]}

    def load(screens):
        path = tmp_path / "flow.yaml"
        path.write_text(json.dumps({**base, "screens": screens}), encoding="utf-8")
        return load_flow(path)

    load({"dir": "screens"})
    load({"match_distance": 20, "band_distance": 12})

    for bad in ("screens", {"dir": ""}, {"match_distance": 65}, {"band_distance": -1}):
        with pytest.raises(FlowError, match="screens"):
            load(bad)


def _write_scene(path: Path) -> None:
    image = np.full((1280, 720, 3), 255, np.uint8)
    cv2.rectangle(image, (50, 200), (650, 400), (0, 0, 0), -1)
    cv2.rectangle(image, (0, 760), (720, 780), (0, 0, 0), -1)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), image)


def _cache_flow(tmp_path: Path, screens: dict | None = None) -> dict:
    _write_scene(tmp_path / "screens" / "main.png")
    return {
        "name": "cache-flow",
        "screens": screens or {"dir": "screens"},
        "steps": [{"action": "wait_text", "keyword": "任务"}],
    }


def _sidecar(path: Path, items: list[dict]) -> None:
    payload = {
        "schema_version": 1,
        "image_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "width": 720,
        "height": 1280,
        "items": items,
    }
    path.with_suffix(".json").write_text(json.dumps(payload), encoding="utf-8")


def _stub_live(monkeypatch, tmp_path: Path) -> Path:
    live = tmp_path / "live.png"
    shutil.copy(tmp_path / "screens" / "main.png", live)
    monkeypatch.setattr(
        runner_module, "capture_screenshot", lambda serial, output, timeout=30: live
    )
    return live


def test_wait_text_uses_screen_cache(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    flow = _cache_flow(tmp_path)
    _sidecar(tmp_path / "screens" / "main.png", [_item("任务")])
    _stub_live(monkeypatch, tmp_path)

    report = run_flow(flow, serial="emulator-5554")

    assert engine.calls == 0
    assert report["steps"][0]["detail"]["cache_hit"] == "main"
    assert report["screen_cache"] == {"hits": 1, "misses": 0, "references": 1}


def test_step_cache_false_bypasses_cache(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    flow = _cache_flow(tmp_path)
    _stub_live(monkeypatch, tmp_path)
    flow["steps"][0]["cache"] = False

    report = run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1
    assert "cache_hit" not in report["steps"][0]["detail"]


def test_tap_when_text_always_uses_live_ocr(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("确定")]])
    _cache_flow(tmp_path)
    _stub_live(monkeypatch, tmp_path)
    flow = {
        "name": "when-text",
        "screens": {"dir": "screens"},
        "steps": [{"action": "tap", "x": 1, "y": 2, "when_text": "确定"}],
    }

    run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1


def test_repeat_while_text_always_uses_live_ocr(
    monkeypatch, stubs, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    _cache_flow(tmp_path)
    _stub_live(monkeypatch, tmp_path)
    flow = {
        "name": "repeat-while",
        "screens": {"dir": "screens"},
        "steps": [
            {
                "action": "repeat",
                "times": 1,
                "while_text": "任务",
                "steps": [{"action": "sleep", "seconds": 0}],
            }
        ],
    }

    run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1


def test_missing_screens_dir_keeps_behavior(monkeypatch, stubs, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    engine = _use_engine(monkeypatch, [[_item("任务")]])
    monkeypatch.setattr(
        runner_module,
        "capture_screenshot",
        lambda serial, output, timeout=30: Path(output),
    )
    flow = {
        "name": "no-screens",
        "screens": {"dir": "missing"},
        "steps": [{"action": "wait_text", "keyword": "任务"}],
    }

    report = run_flow(flow, serial="emulator-5554")

    assert engine.calls == 1
    assert report["screen_cache"] is None


def test_run_flow_default_output_honors_env(stubs, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("EMULENS_OUTPUT_DIR", str(tmp_path / "out"))
    flow = {"name": "out", "steps": [{"action": "tap", "x": 1, "y": 2}]}

    report = run_flow(flow, serial="s")

    assert Path(report["report_path"]).parent == tmp_path / "out" / "flows"


def _noise_image(path, width=200, height=120, seed=0):
    image = np.random.default_rng(seed).integers(0, 256, (height, width, 3), np.uint8)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), image)
    return image


def _capture_from(monkeypatch, source) -> None:
    def fake_capture(serial, output, timeout=30):
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(source).read_bytes())
        return target

    monkeypatch.setattr(runner_module, "capture_screenshot", fake_capture)


def test_wait_image_matches_template(monkeypatch, stubs, tmp_path: Path) -> None:
    image = _noise_image(tmp_path / "screen.png")
    template = tmp_path / "templates" / "icon.png"
    template.parent.mkdir()
    cv2.imwrite(str(template), image[30:70, 50:110])
    _capture_from(monkeypatch, tmp_path / "screen.png")
    flow = {
        "name": "image",
        "steps": [{"action": "wait_image", "template": str(template), "timeout": 1}],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    detail = report["steps"][0]["detail"]
    assert detail["bbox"] == [50, 30, 60, 40]
    assert detail["center"] == [80, 50]
    assert detail["confidence"] == 1.0


def test_tap_image_taps_match_center(monkeypatch, stubs, tmp_path: Path) -> None:
    image = _noise_image(tmp_path / "screen.png")
    template = tmp_path / "icon.png"
    cv2.imwrite(str(template), image[10:30, 40:80])
    _capture_from(monkeypatch, tmp_path / "screen.png")
    flow = {
        "name": "tapimage",
        "steps": [{"action": "tap_image", "template": str(template)}],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert stubs["tapped"] == [("s", 60, 20)]


def test_wait_image_times_out(monkeypatch, stubs, tmp_path: Path) -> None:
    _noise_image(tmp_path / "screen.png")
    _noise_image(tmp_path / "other.png", width=40, height=40, seed=7)
    flow = {
        "name": "timeout",
        "steps": [
            {
                "action": "wait_image",
                "template": str(tmp_path / "other.png"),
                "threshold": 0.99,
                "timeout": 0,
                "interval": 0,
            }
        ],
    }
    _capture_from(monkeypatch, tmp_path / "screen.png")

    with pytest.raises(FlowError, match="等待图片超时"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_wait_image_requires_existing_template(stubs, tmp_path: Path) -> None:
    flow = {
        "name": "missing",
        "steps": [{"action": "wait_image", "template": str(tmp_path / "nope.png")}],
    }

    with pytest.raises(FlowError, match="模板不存在"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_wait_image_rejects_bad_threshold(monkeypatch, stubs, tmp_path: Path) -> None:
    image = _noise_image(tmp_path / "screen.png")
    template = tmp_path / "icon.png"
    cv2.imwrite(str(template), image[10:30, 40:80])
    flow = {
        "name": "badthreshold",
        "steps": [
            {"action": "wait_image", "template": str(template), "threshold": 0}
        ],
    }

    with pytest.raises(FlowError, match="阈值"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])
    assert all("-fail-" in path for path in stubs["captured"])


def test_wait_image_resolves_template_relative_to_flow_file(
    monkeypatch, stubs, tmp_path: Path
) -> None:
    image = _noise_image(tmp_path / "screen.png")
    flow_dir = tmp_path / "project"
    template = flow_dir / "templates" / "icon.png"
    template.parent.mkdir(parents=True)
    cv2.imwrite(str(template), image[10:30, 40:80])
    flow_path = flow_dir / "demo.yaml"
    flow_path.write_text(
        "name: relative\nsteps:\n  - action: wait_image\n    template: templates/icon.png\n",
        encoding="utf-8",
    )
    _capture_from(monkeypatch, tmp_path / "screen.png")

    report = run_flow(flow_path, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert report["steps"][0]["detail"]["center"] == [60, 20]


def test_wait_image_optional_skips_on_timeout(monkeypatch, stubs, tmp_path: Path) -> None:
    _noise_image(tmp_path / "screen.png")
    _noise_image(tmp_path / "other.png", width=40, height=40, seed=7)
    flow = {
        "name": "optional",
        "steps": [
            {
                "action": "wait_image",
                "template": str(tmp_path / "other.png"),
                "threshold": 0.99,
                "timeout": 0,
                "optional": True,
            }
        ],
    }
    _capture_from(monkeypatch, tmp_path / "screen.png")

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["steps"][0]["status"] == "skipped"


def test_cancel_stops_remaining_steps(stubs, monkeypatch) -> None:
    from emulens.scheduler.scheduler import TaskCancelled, set_cancel_event

    event = threading.Event()

    def tap_then_cancel(serial, x, y):
        stubs["tapped"].append((serial, x, y))
        event.set()

    monkeypatch.setattr(runner_module, "tap", tap_then_cancel)
    set_cancel_event(event)
    flow = {
        "name": "cancel-demo",
        "steps": [
            {"action": "tap", "x": 1, "y": 2},
            {"action": "type_text", "text": "x"},
        ],
    }
    try:
        with pytest.raises(TaskCancelled):
            run_flow(flow, serial="s", output_dir=stubs["output_dir"])
    finally:
        set_cancel_event(None)

    report = json.loads(
        next(Path(stubs["output_dir"]).glob("cancel-demo-*.json")).read_text()
    )
    assert report["status"] == "cancelled"
    assert [step["status"] for step in report["steps"]] == ["success", "cancelled"]
    assert stubs["typed"] == []


def test_wait_text_stops_when_cancelled(monkeypatch, stubs) -> None:
    from emulens.scheduler.scheduler import TaskCancelled, set_cancel_event

    event = threading.Event()

    class Engine:
        def predict(self, image, *, device=None, region=None):
            event.set()
            return {"ocr": {"items": []}}

    monkeypatch.setattr(runner_module, "get_ocr_engine", lambda: Engine())
    set_cancel_event(event)
    flow = {
        "name": "cancel-wait",
        "steps": [{"action": "wait_text", "keyword": "登录", "timeout": 30}],
    }
    try:
        with pytest.raises(TaskCancelled):
            run_flow(flow, serial="s", output_dir=stubs["output_dir"])
    finally:
        set_cancel_event(None)

    report = json.loads(
        next(Path(stubs["output_dir"]).glob("cancel-wait-*.json")).read_text()
    )
    assert report["status"] == "cancelled"


def test_tap_any_taps_first_matching_condition(monkeypatch, stubs) -> None:
    engine = _use_engine(
        monkeypatch,
        [[_item("累计签到", [662, 198]), _item("充值瓜分", [400, 300])]],
    )
    flow = {
        "name": "tap-any",
        "steps": [
            {
                "action": "tap_any",
                "conditions": [
                    {"when_text": "累计签到", "x": 662, "y": 198},
                    {"when_text": "充值瓜分", "x": 655, "y": 170},
                ],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    step = report["steps"][0]
    assert step["status"] == "success"
    assert step["detail"]["when_text"] == "累计签到"
    assert step["detail"]["matched"] == "累计签到"
    assert stubs["tapped"] == [("s", 662, 198)]
    assert engine.calls == 1
    assert len(stubs["captured"]) == 1


def test_tap_any_matches_later_condition(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("充值瓜分", [400, 300])]])
    flow = {
        "name": "tap-any",
        "steps": [
            {
                "action": "tap_any",
                "conditions": [
                    {"when_text": "累计签到", "x": 662, "y": 198},
                    {"when_text": "充值瓜分", "x": 655, "y": 170},
                ],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["steps"][0]["detail"]["when_text"] == "充值瓜分"
    assert report["steps"][0]["detail"]["condition"] == 2
    assert stubs["tapped"] == [("s", 655, 170)]


def test_tap_any_condition_region_limits_matching(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("签到", [100, 300])]])
    flow = {
        "name": "tap-any",
        "steps": [
            {
                "action": "tap_any",
                "conditions": [
                    {
                        "when_text": "签到",
                        "x": 662,
                        "y": 198,
                        "region": [600, 100, 120, 160],
                    }
                ],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["steps"][0]["detail"]["skipped"] is True
    assert stubs["tapped"] == []


def test_tap_any_skips_when_nothing_matches(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("其他", [400, 300])]])
    flow = {
        "name": "tap-any",
        "steps": [
            {
                "action": "tap_any",
                "conditions": [{"when_text": "充值瓜分", "x": 655, "y": 170}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["steps"][0]["detail"]["skipped"] is True
    assert stubs["tapped"] == []


def test_tap_any_requires_conditions(stubs) -> None:
    flow = {"name": "tap-any", "steps": [{"action": "tap_any"}]}

    with pytest.raises(FlowError, match="conditions"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_repeat_optional_nested_step_is_skipped(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "repeat-optional",
        "steps": [
            {
                "action": "repeat",
                "times": 2,
                "steps": [
                    {"action": "wait_text", "keyword": "新手场", "timeout": 0, "optional": True},
                    {"action": "tap", "x": 1, "y": 2},
                ],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert report["status"] == "success"
    assert stubs["tapped"] == [("s", 1, 2)] * 2
    assert report["steps"][0]["detail"]["skipped"] == 2


def test_repeat_nested_failure_propagates(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[]])
    flow = {
        "name": "repeat-required",
        "steps": [
            {
                "action": "repeat",
                "times": 1,
                "steps": [{"action": "wait_text", "keyword": "新手场", "timeout": 0}],
            }
        ],
    }

    with pytest.raises(FlowError, match="等待超时"):
        run_flow(flow, serial="s", output_dir=stubs["output_dir"])


def test_repeat_optional_does_not_swallow_cancel(monkeypatch, stubs) -> None:
    from emulens.scheduler.scheduler import TaskCancelled, set_cancel_event

    event = threading.Event()

    class Engine:
        def predict(self, image, *, device=None, region=None):
            event.set()
            return {"ocr": {"items": []}}

    monkeypatch.setattr(runner_module, "get_ocr_engine", lambda: Engine())
    set_cancel_event(event)
    flow = {
        "name": "repeat-cancel",
        "steps": [
            {
                "action": "repeat",
                "times": 3,
                "steps": [{"action": "wait_text", "keyword": "x", "timeout": 30, "optional": True}],
            }
        ],
    }
    try:
        with pytest.raises(TaskCancelled):
            run_flow(flow, serial="s", output_dir=stubs["output_dir"])
    finally:
        set_cancel_event(None)


def test_repeat_while_gone_text_stops_when_text_appears(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[], [_item("自动")]])
    flow = {
        "name": "repeat-until",
        "steps": [
            {
                "action": "repeat",
                "times": 3,
                "while_gone_text": "自动",
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == [("s", 1, 2)]
    assert report["steps"][0]["detail"]["ran"] == 1


def test_repeat_while_gone_text_breaks_before_first_round(monkeypatch, stubs) -> None:
    _use_engine(monkeypatch, [[_item("自动")]])
    flow = {
        "name": "repeat-until",
        "steps": [
            {
                "action": "repeat",
                "times": 3,
                "while_gone_text": "自动",
                "steps": [{"action": "tap", "x": 1, "y": 2}],
            }
        ],
    }

    report = run_flow(flow, serial="s", output_dir=stubs["output_dir"])

    assert stubs["tapped"] == []
    assert report["steps"][0]["detail"]["ran"] == 0
