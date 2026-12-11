"""MCP server exposing EmuLens device, OCR and vision tools over stdio."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from emulens.adb_capture import (
    _safe_serial,
    capture_screenshot,
)
from emulens.adb_capture import get_device_info as adb_device_info
from emulens.adb_capture import list_devices as adb_list_devices
from emulens.adb_input import clear_text as adb_clear_text
from emulens.adb_input import keyevent as adb_keyevent
from emulens.adb_input import launch_app as adb_launch_app
from emulens.adb_input import swipe as adb_swipe
from emulens.adb_input import tap as adb_tap
from emulens.adb_input import tap_text as adb_tap_text
from emulens.adb_input import type_text as adb_type_text
from emulens.flows import run_flow as run_flow_file
from emulens.flows.store import list_flows as list_flow_files
from emulens.flows.store import read_flow as read_flow_text
from emulens.flows.store import write_flow as save_flow
from emulens.ocr import get_ocr_engine
from emulens.scheduler import get_scheduler
from emulens.scheduler.operations import submit_batch
from emulens.vision.text_locator import find_text as locate_text

mcp = FastMCP(
    "emulens",
    instructions=(
        "EmuLens 使用本机 ADB 操作 Android 模拟器，界面文字为中文。\n"
        "首次使用先调用 list_devices 获取 serial（如 emulator-5554），"
        "后续设备操作都要传该 serial。\n"
        "单次定位或点击优先用 tap_text(serial, keyword)，一步完成截图、识别、定位与点击；"
        "需要坐标时先 capture_screen 拿到图片路径，再 find_text_coordinates(path, keyword)。"
        "滚动、输入文本、按键分别用 swipe、type_text、keyevent。\n"
        "多步骤测试用流程：list_flows 查看现有 YAML，write_flow 写入（会校验），"
        "run_flow 执行并返回每步报告。"
        "流程中位置固定的 wait_text/assert_text/wait_gone 加 region=[x, y, w, h] 限定识别区域，"
        "可显著降低 OCR 耗时并减少误匹配。\n"
        "ocr_batch 提交后台任务后，用 get_task_status 轮询。\n"
        "注意：首次 OCR 会加载模型，可能很慢，属正常；"
        "tap_text 未找到文本时返回工具错误（消息以「未找到文本：」开头），"
        "可改用 mode=\"fuzzy\" 或 ignore_case=True 重试。"
    ),
)


def _predict(
    image: str | Path,
    device: dict[str, str] | None = None,
    *,
    region: tuple[int, int, int, int] | None = None,
) -> dict:
    return get_ocr_engine().predict(image, device=device, region=region)


def _region(region: list[int] | None) -> tuple[int, int, int, int] | None:
    if region is None:
        return None
    if len(region) != 4:
        raise ValueError("region 需要 [x, y, w, h]")
    return (region[0], region[1], region[2], region[3])


def _find(
    path: str,
    keyword: str,
    *,
    region: list[int] | None = None,
    **kwargs,
) -> list[dict]:
    result = get_ocr_engine().predict(path, region=_region(region))
    return locate_text(result["ocr"]["items"], keyword, **kwargs)


@mcp.tool()
def list_devices() -> dict:
    """列出已连接的 ADB 设备。"""
    return {"devices": adb_list_devices()}


@mcp.tool()
def get_device_info(serial: str) -> dict:
    """获取设备型号、分辨率与 Android 版本（serial 例如 emulator-5554）。"""
    return adb_device_info(serial)


@mcp.tool()
def capture_screen(serial: str) -> dict:
    """截取指定设备屏幕并保存到 output/。"""
    target = Path("output") / f"{_safe_serial(serial)}.png"
    return {"serial": serial, "status": "success", "path": str(capture_screenshot(serial, target))}


@mcp.tool()
def ocr_image(path: str, region: list[int] | None = None) -> dict:
    """识别本地图片中的文字，返回文本、置信度和坐标框；
    region=[x, y, w, h] 限定识别区域。"""
    return _predict(path, region=_region(region))


@mcp.tool()
def ocr_device(serial: str, region: list[int] | None = None) -> dict:
    """截取指定设备屏幕并识别文字；region=[x, y, w, h] 限定识别区域。"""
    parsed_region = _region(region)
    target = Path("output") / f"{_safe_serial(serial)}.png"
    return _predict(
        capture_screenshot(serial, target),
        device={"serial": serial},
        region=parsed_region,
    )


@mcp.tool()
def ocr_batch(serials: list[str], region: list[int] | None = None) -> dict:
    """提交多设备截图+识别任务，返回任务 ID 列表；region=[x, y, w, h] 限定识别区域。"""
    parsed_region = _region(region)
    return {
        "status": "queued",
        "task_ids": submit_batch(get_scheduler(), serials, region=parsed_region),
    }


@mcp.tool()
def find_text(
    path: str,
    keyword: str,
    mode: str = "contains",
    ignore_case: bool = False,
    min_confidence: float | None = None,
    region: list[int] | None = None,
) -> dict:
    """识别图片并查找关键词，返回文字、置信度、边界框与中心点；
    region=[x, y, w, h] 限定识别区域。"""
    matches = _find(
        path,
        keyword,
        region=region,
        mode=mode,
        ignore_case=ignore_case,
        min_confidence=min_confidence,
    )
    return {"keyword": keyword, "matches": matches}


@mcp.tool()
def find_text_coordinates(
    path: str,
    keyword: str,
    mode: str = "contains",
    ignore_case: bool = False,
    min_confidence: float | None = None,
    region: list[int] | None = None,
) -> dict:
    """查找关键词并只返回匹配文字的中心坐标；region=[x, y, w, h] 限定识别区域。"""
    matches = _find(
        path,
        keyword,
        region=region,
        mode=mode,
        ignore_case=ignore_case,
        min_confidence=min_confidence,
    )
    return {
        "coordinates": [
            list(item["center"]) for item in matches if item.get("center")
        ]
    }


@mcp.tool()
def tap(serial: str, x: int, y: int) -> dict:
    """点击设备屏幕坐标（像素）。"""
    return adb_tap(serial, x, y)


@mcp.tool()
def tap_text(
    serial: str,
    keyword: str,
    mode: str = "contains",
    ignore_case: bool = False,
    min_confidence: float | None = None,
    region: list[int] | None = None,
) -> dict:
    """截图识别并点击第一个匹配文本的中心坐标；region=[x, y, w, h] 限定识别区域。"""
    return adb_tap_text(
        serial,
        keyword,
        mode=mode,
        ignore_case=ignore_case,
        min_confidence=min_confidence,
        region=_region(region),
    )


@mcp.tool()
def swipe(
    serial: str,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration_ms: int = 300,
) -> dict:
    """从 (x1, y1) 滑动到 (x2, y2)，duration_ms 为滑动时长（毫秒）。"""
    return adb_swipe(serial, x1, y1, x2, y2, duration_ms=duration_ms)


@mcp.tool()
def type_text(serial: str, text: str) -> dict:
    """向设备当前焦点输入文本；非 ASCII 文本需要已启用 ADBKeyboard。"""
    return adb_type_text(serial, text)


@mcp.tool()
def keyevent(serial: str, key: str | int) -> dict:
    """发送按键事件：back/home/enter/menu/tab 或 Android keycode（如 4）。"""
    return adb_keyevent(serial, key)


@mcp.tool()
def clear_text(serial: str, count: int = 32) -> dict:
    """清空输入框：光标移到末尾后删除 count 个字符。"""
    return adb_clear_text(serial, count)


@mcp.tool()
def launch_app(serial: str, package: str) -> dict:
    """按包名启动 App，返回启动的 component。"""
    return adb_launch_app(serial, package)


@mcp.tool()
def list_flows() -> dict:
    """列出流程库中的 YAML 文件（默认 flows/，可用 EMULENS_FLOWS_DIR 覆盖）。"""
    return {"flows": list_flow_files()}


@mcp.tool()
def read_flow(path: str) -> dict:
    """读取流程 YAML 原文，用于修改前查看。"""
    return {"path": path, "content": read_flow_text(path)}


@mcp.tool()
def write_flow(path: str, content: str) -> dict:
    """创建或覆盖流程 YAML，写入前校验语法与动作，返回 name 与步骤数；
    位置固定的 wait_text/assert_text/wait_gone 建议加 region=[x, y, w, h] 降低 OCR 耗时。"""
    return save_flow(path, content)


@mcp.tool()
def run_flow(path: str, serial: str, variables: dict[str, str] | None = None) -> dict:
    """执行声明式 YAML 流程文件，返回每步状态、耗时与报告路径。"""
    return run_flow_file(path, serial=serial, variables=variables)


@mcp.tool()
def get_task_status(task_id: str) -> dict:
    """查询任务状态与结果（task_id 由 ocr_batch 返回）。"""
    return get_scheduler().get(task_id)


def main() -> None:
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()