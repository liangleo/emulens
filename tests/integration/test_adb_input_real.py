"""Real-device input smoke tests.

Run with: EMULENS_RUN_ADB=1 uv run pytest -m integration
Optional: EMULENS_ADB_SERIAL=<serial> picks a device; otherwise the first online one.
"""

from __future__ import annotations

import os
import subprocess
import time
from xml.etree import ElementTree

import pytest

from emulens.adb_capture import list_devices
from emulens.adb_input import clear_text, keyevent, launch_app, swipe, type_text

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("EMULENS_RUN_ADB"),
        reason="设置 EMULENS_RUN_ADB=1 才运行真机输入测试",
    ),
]

SETTINGS_PACKAGE = "com.android.settings"
SETTINGS_MAIN = "com.android.settings/com.android.settings.Settings"
SEARCH_ACTIVITIES = (
    "com.android.settings.intelligence/com.android.settings.intelligence.search.SearchActivity",
    "com.android.settings/com.android.settings.search.SearchActivity",
)


def _adb(serial: str, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["adb", "-s", serial, *args],
        capture_output=True,
        timeout=30,
    )


def _wait_for(predicate, timeout: float = 10.0, interval: float = 0.5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return predicate()


def _focus(serial: str) -> str:
    output = _adb(serial, "shell", "dumpsys", "window").stdout.decode(
        "utf-8", errors="replace"
    )
    for line in output.splitlines():
        if "mCurrentFocus=" in line:
            return line.strip()
    return ""


def _ui_texts(serial: str) -> list[str]:
    _adb(serial, "shell", "uiautomator", "dump", "/sdcard/ui.xml")
    raw = _adb(serial, "shell", "cat", "/sdcard/ui.xml").stdout
    if not raw.strip():
        return []
    try:
        root = ElementTree.fromstring(raw.decode("utf-8", errors="replace"))
    except ElementTree.ParseError:
        return []
    return [node.get("text", "") for node in root.iter("node")]


def _screenshot(serial: str) -> bytes:
    return _adb(serial, "exec-out", "screencap", "-p").stdout


def _installed(serial: str, package: str) -> bool:
    output = _adb(serial, "shell", "pm", "list", "packages", package).stdout
    return package.encode() in output


def _open_search(serial: str) -> bool:
    for component in SEARCH_ACTIVITIES:
        _adb(serial, "shell", "am", "start", "-n", component)
        package = component.split("/")[0]
        if _wait_for(lambda: package in _focus(serial), timeout=4):
            time.sleep(0.5)
            return True
    return False


@pytest.fixture(scope="module")
def serial() -> str:
    try:
        devices = [
            device["serial"]
            for device in list_devices()
            if device.get("state") == "device"
        ]
    except RuntimeError as exc:
        pytest.skip(f"无法列出 ADB 设备：{exc}")

    chosen = os.getenv("EMULENS_ADB_SERIAL")
    if chosen:
        if chosen not in devices:
            pytest.skip(f"设备不在线：{chosen}")
        device = chosen
    elif devices:
        device = devices[0]
    else:
        pytest.skip("没有在线 ADB 设备")

    yield device
    try:
        keyevent(device, "home")
    except Exception:
        pass


def test_keyevent_home_brings_launcher(serial: str) -> None:
    result = keyevent(serial, "home")

    assert result == {"serial": serial, "key": "KEYCODE_HOME", "status": "success"}
    focus = _wait_for(lambda: "launcher" in _focus(serial).lower())
    assert focus, "按 home 后前台不是 Launcher"


def test_launch_app_opens_settings(serial: str) -> None:
    if not _installed(serial, SETTINGS_PACKAGE):
        pytest.skip(f"设备未安装 {SETTINGS_PACKAGE}")

    _adb(serial, "shell", "am", "force-stop", SETTINGS_PACKAGE)
    result = launch_app(serial, SETTINGS_PACKAGE)

    assert result["status"] == "success"
    assert result["package"] == SETTINGS_PACKAGE
    focus = _wait_for(lambda: SETTINGS_MAIN in _focus(serial))
    assert focus, "launch_app 后前台不是 Settings"


def test_swipe_scrolls_settings(serial: str) -> None:
    if not _installed(serial, SETTINGS_PACKAGE):
        pytest.skip(f"设备未安装 {SETTINGS_PACKAGE}")

    _adb(serial, "shell", "am", "force-stop", SETTINGS_PACKAGE)
    launch_app(serial, SETTINGS_PACKAGE)
    assert _wait_for(lambda: SETTINGS_MAIN in _focus(serial)), "Settings 未打开"
    time.sleep(1)

    before = _screenshot(serial)
    result = swipe(serial, 360, 1000, 360, 300, duration_ms=500)
    time.sleep(0.5)
    after = _screenshot(serial)

    assert result["status"] == "success"
    assert result["from"] == [360, 1000]
    assert before != after, "swipe 后画面未变化"


def test_type_text_and_clear_text_round_trip(serial: str) -> None:
    if not _open_search(serial):
        pytest.skip("设备上没有可用的设置搜索页")

    result = type_text(serial, "hello123")

    assert result["status"] == "success"
    assert result["input"] == "input"
    assert _wait_for(lambda: "hello123" in _ui_texts(serial)), "输入框中没有 hello123"

    cleared = clear_text(serial, 8)

    assert cleared == {"serial": serial, "count": 8, "status": "success"}
    assert _wait_for(lambda: "hello123" not in _ui_texts(serial)), "clear_text 未清空输入框"


def test_type_text_non_ascii(serial: str) -> None:
    if not _open_search(serial):
        pytest.skip("设备上没有可用的设置搜索页")

    try:
        result = type_text(serial, "测试")
    except RuntimeError as exc:
        pytest.skip(str(exc))

    assert result["input"] == "adbkeyboard"
    assert _wait_for(lambda: "测试" in _ui_texts(serial)), "输入框中没有中文"
    clear_text(serial, 4)