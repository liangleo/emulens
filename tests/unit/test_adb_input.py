from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import emulens.adb_input as input_module
from emulens.adb_input import (
    clear_text,
    keyevent,
    launch_app,
    swipe,
    tap,
    tap_text,
    type_text,
)


class FakeEngine:
    def __init__(self, items: list[dict]) -> None:
        self.items = items
        self.calls: list[dict] = []

    def predict(self, image, *, device=None, region=None) -> dict:
        self.calls.append({"image": str(image), "device": device, "region": region})
        return {"ocr": {"items": self.items}}


def _completed(stdout: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(["adb"], 0, stdout, b"")


def _stub_capture(monkeypatch) -> None:
    monkeypatch.setattr(
        input_module,
        "capture_screenshot",
        lambda serial, output, timeout=30: Path(output),
    )


def test_tap_runs_adb_input_tap(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    result = tap("emulator-5554", 100, 200)

    assert calls == [("-s", "emulator-5554", "shell", "input", "tap", "100", "200")]
    assert result == {
        "serial": "emulator-5554",
        "x": 100,
        "y": 200,
        "status": "success",
    }


@pytest.mark.parametrize("x,y", [(-1, 10), (10, -1)])
def test_tap_rejects_negative_coordinates(monkeypatch, x: int, y: int) -> None:
    monkeypatch.setattr(
        input_module, "_run_adb", lambda *a, **k: pytest.fail("不应执行 adb")
    )

    with pytest.raises(ValueError, match="非负"):
        tap("emulator-5554", x, y)


def test_tap_text_taps_first_match_center(monkeypatch, tmp_path: Path) -> None:
    engine = FakeEngine(
        [
            {"text": "开始游戏", "confidence": 0.99, "bbox": None, "center": [5, 5]},
            {"text": "开始游戏2", "confidence": 0.9, "bbox": None, "center": [50, 50]},
        ]
    )
    monkeypatch.setattr(input_module, "get_ocr_engine", lambda: engine)
    _stub_capture(monkeypatch)
    tapped: dict = {}
    monkeypatch.setattr(
        input_module,
        "tap",
        lambda serial, x, y: tapped.update(serial=serial, x=x, y=y),
    )

    result = tap_text("emulator-5554", "开始游戏", output_dir=tmp_path)

    assert tapped == {"serial": "emulator-5554", "x": 5, "y": 5}
    assert result == {
        "serial": "emulator-5554",
        "keyword": "开始游戏",
        "text": "开始游戏",
        "x": 5,
        "y": 5,
        "status": "success",
    }
    assert engine.calls[0]["device"] == {"serial": "emulator-5554"}


def test_tap_text_passes_region(monkeypatch, tmp_path: Path) -> None:
    engine = FakeEngine(
        [{"text": "确定", "confidence": 0.9, "bbox": None, "center": [1, 2]}]
    )
    monkeypatch.setattr(input_module, "get_ocr_engine", lambda: engine)
    _stub_capture(monkeypatch)
    monkeypatch.setattr(input_module, "tap", lambda serial, x, y: None)

    tap_text("emulator-5554", "确定", region=(0, 0, 100, 50), output_dir=tmp_path)

    assert engine.calls[0]["region"] == (0, 0, 100, 50)


def test_tap_text_raises_when_not_found(monkeypatch, tmp_path: Path) -> None:
    engine = FakeEngine(
        [{"text": "设置", "confidence": 0.9, "bbox": None, "center": [1, 2]}]
    )
    monkeypatch.setattr(input_module, "get_ocr_engine", lambda: engine)
    _stub_capture(monkeypatch)
    monkeypatch.setattr(
        input_module, "tap", lambda *a: pytest.fail("未匹配时不应点击")
    )

    with pytest.raises(RuntimeError, match="未找到文本"):
        tap_text("emulator-5554", "开始游戏", output_dir=tmp_path)


def test_swipe_runs_adb_input_swipe(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    result = swipe("emulator-5554", 10, 20, 30, 40, duration_ms=300)

    assert calls == [
        (
            "-s",
            "emulator-5554",
            "shell",
            "input",
            "swipe",
            "10",
            "20",
            "30",
            "40",
            "300",
        )
    ]
    assert result["status"] == "success"


def test_type_text_escapes_spaces(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        input_module,
        "_run_adb",
        lambda *args, **kwargs: calls.append(args) or _completed(),
    )

    type_text("emulator-5554", "hello world")

    assert calls == [("-s", "emulator-5554", "shell", "input text hello%sworld")]


def test_type_text_quotes_shell_metacharacters(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        input_module,
        "_run_adb",
        lambda *args, **kwargs: calls.append(args) or _completed(),
    )

    type_text("emulator-5554", "a&b")

    assert calls == [("-s", "emulator-5554", "shell", "input text 'a&b'")]


def test_type_text_rejects_empty(monkeypatch) -> None:
    monkeypatch.setattr(
        input_module, "_run_adb", lambda *a, **k: pytest.fail("不应执行 adb")
    )

    with pytest.raises(ValueError, match="不能为空"):
        type_text("emulator-5554", "")


def test_type_text_uses_adbkeyboard_for_unicode(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[-4:] == ("settings", "get", "secure", "default_input_method"):
            return _completed(b"com.android.adbkeyboard/.AdbIME\n")
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    type_text("emulator-5554", "张三")

    assert calls[-1] == (
        "-s",
        "emulator-5554",
        "shell",
        "am broadcast -a ADB_INPUT_TEXT --es msg '张三'",
    )


def test_type_text_unicode_requires_adbkeyboard(monkeypatch) -> None:
    def fake_run(*args, **kwargs):
        if args[-4:] == ("settings", "get", "secure", "default_input_method"):
            return _completed(b"com.android.inputmethod.pinyin/.InputService\n")
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    with pytest.raises(RuntimeError, match="ADBKeyboard"):
        type_text("emulator-5554", "张三")


def test_keyevent_maps_names_and_passes_codes(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        input_module,
        "_run_adb",
        lambda *args, **kwargs: calls.append(args) or _completed(),
    )

    keyevent("emulator-5554", "back")
    keyevent("emulator-5554", "4")

    assert calls == [
        ("-s", "emulator-5554", "shell", "input", "keyevent", "KEYCODE_BACK"),
        ("-s", "emulator-5554", "shell", "input", "keyevent", "4"),
    ]


def test_launch_app_resolves_launcher_activity(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        if "resolve-activity" in args:
            return _completed(b"cn.xkfk.games.starwars/.MainActivity\n")
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    result = launch_app("emulator-5554", "cn.xkfk.games.starwars")

    assert calls[0][:4] == ("-s", "emulator-5554", "shell", "cmd")
    assert calls[1] == (
        "-s",
        "emulator-5554",
        "shell",
        "am",
        "start",
        "-n",
        "cn.xkfk.games.starwars/.MainActivity",
    )
    assert result["status"] == "success"


def test_launch_app_falls_back_to_monkey(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        if "resolve-activity" in args:
            raise RuntimeError("ADB 命令失败：cmd: inaccessible or not found")
        return _completed()

    monkeypatch.setattr(input_module, "_run_adb", fake_run)

    launch_app("emulator-5554", "cn.xkfk.games.starwars")

    assert calls[1] == (
        "-s",
        "emulator-5554",
        "shell",
        "monkey",
        "-p",
        "cn.xkfk.games.starwars",
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
    )


def test_clear_text_sends_end_then_deletes(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        input_module,
        "_run_adb",
        lambda *args, **kwargs: calls.append(args) or _completed(),
    )

    clear_text("emulator-5554", count=3)

    assert calls[0] == ("-s", "emulator-5554", "shell", "input", "keyevent", "KEYCODE_MOVE_END")
    assert calls[1:] == [
        ("-s", "emulator-5554", "shell", "input", "keyevent", "KEYCODE_DEL"),
        ("-s", "emulator-5554", "shell", "input", "keyevent", "KEYCODE_DEL"),
        ("-s", "emulator-5554", "shell", "input", "keyevent", "KEYCODE_DEL"),
    ]

def test_swipe_rejects_negative_coordinates(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(input_module, "_run_adb", lambda *args, **kwargs: calls.append(args))

    with pytest.raises(ValueError, match="坐标"):
        swipe("emulator-5554", -1, 0, 10, 10)

    assert calls == []


def test_keyevent_rejects_unknown_key(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(input_module, "_run_adb", lambda *args, **kwargs: calls.append(args))

    with pytest.raises(ValueError, match="未知按键"):
        keyevent("emulator-5554", "not-a-key")

    assert calls == []


def test_keyevent_accepts_numeric_code(monkeypatch) -> None:
    monkeypatch.setattr(input_module, "_run_adb", lambda *args, **kwargs: _completed())

    assert keyevent("emulator-5554", 4)["key"] == "4"
