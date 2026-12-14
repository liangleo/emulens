"""MCP server exposing EmuLens device, OCR and vision tools over stdio."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image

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
from emulens.config import output_dir
from emulens.flows import FlowError
from emulens.flows import run_flow as run_flow_file
from emulens.flows.store import flows_dir, resolve_flow_path
from emulens.flows.store import list_flows as list_flow_files
from emulens.flows.store import read_flow as read_flow_text
from emulens.flows.store import write_flow as save_flow
from emulens.image_processor import load_image, save_image
from emulens.ocr import get_ocr_engine
from emulens.scheduler import get_scheduler
from emulens.scheduler.operations import submit_batch
from emulens.vision.region import normalize_region
from emulens.vision.template import match_template, validate_threshold
from emulens.vision.text_locator import find_text as locate_text

mcp = FastMCP(
    "emulens",
    instructions=(
        "EmuLens 使用本机 ADB 操作 Android 模拟器，界面文字为中文。\n"
        "首次使用先调用 list_devices 获取 serial（如 emulator-5554），"
        "后续设备操作都要传该 serial。\n"
        "单次定位或点击优先用 tap_text(serial, keyword)，一步完成截图、识别、定位与点击；"
        "需要坐标时先 capture_screen 拿到图片路径，再 find_text_coordinates(path, keyword)。"
        "需要亲眼看画面（挑参考图、确认弹窗、排查流程失败）时用 read_screenshot(图片路径)，"
        "它返回图片本身而不是文字。"
        "图标等没有文字的元素用 find_image/tap_image 定位点击；"
        "模板先用 crop_screenshot 从截图裁出并存到 flows/<项目>/templates/。"
        "滚动、输入文本、按键分别用 swipe、type_text、keyevent。\n"
        "多步骤测试用流程：list_flows 查看现有 YAML，write_flow 写入（会校验），"
        "run_flow 执行并返回每步报告；"
        "长流程（可能超过客户端调用超时）用 submit_flow 提交后台，再用 get_task_status 轮询；"
        "要中止后台任务用 cancel_task（运行中的任务在当前步骤结束后停止）；"
        "编写或修改流程前先调用 flow_guide 获取全部动作与参数。"
        "流程里图标类元素用 wait_image/tap_image，"
        "模板放流程同目录 templates/（用 crop_screenshot 裁）。"
        "流程跑通后如发现某界面会被反复使用，先建议用户添加参考截图；确认后优先用 "
        "promote_screen_reference(报告里的截图路径, 项目, 名称) 复制，"
        "界面已不在设备上且无留存截图时"
        "才用 capture_screen(serial, path=\"<项目>/screens/<界面>.png\") 现截；"
        "不要未经确认自动添加，加完重跑一次确认 screen_cache.hits 增加。"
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


def _find(
    path: str,
    keyword: str,
    *,
    region: list[int] | None = None,
    **kwargs,
) -> list[dict]:
    result = get_ocr_engine().predict(path, region=normalize_region(region))
    return locate_text(result["ocr"]["items"], keyword, **kwargs)


@mcp.tool()
def list_devices() -> dict:
    """列出已连接的 ADB 设备。"""
    return {"devices": adb_list_devices()}


@mcp.tool()
def get_device_info(serial: str) -> dict:
    """获取设备型号、分辨率与 Android 版本（serial 例如 emulator-5554）。"""
    return adb_device_info(serial)


def _flow_asset_path(value: str) -> Path:
    root = flows_dir()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.expanduser().resolve()
    if root not in resolved.parents:
        raise ValueError(f"截图路径必须位于 flows 目录内：{value}（{root}）")
    if resolved.suffix.lower() != ".png":
        raise ValueError(f"路径必须是 PNG：{value}")
    return resolved


def _template_path(value: str) -> Path:
    path = _flow_asset_path(value)
    if not path.is_file():
        raise ValueError(f"模板不存在：{value}")
    return path


def _output_asset_path(value: str) -> Path:
    root = output_dir().expanduser().resolve()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.expanduser().resolve()
    if root not in resolved.parents:
        raise ValueError(f"截图来源必须位于 output 目录内：{value}（{root}）")
    if resolved.suffix.lower() != ".png":
        raise ValueError(f"截图来源必须是 PNG：{value}")
    if not resolved.is_file():
        raise ValueError(f"截图不存在：{value}")
    return resolved


def _asset_target(project: str, name: str, folder: str) -> Path:
    stem = name[:-4] if name.lower().endswith(".png") else name
    if not stem or Path(stem).name != stem or stem in {".", ".."}:
        raise ValueError(f"名称必须是不含路径的文件名：{name}")
    root = flows_dir()
    target = (root / project / folder / f"{stem}.png").resolve()
    if root not in target.parents:
        raise ValueError(f"路径必须位于 flows 目录内：{project}")
    return target


def _reference_target(project: str, name: str) -> Path:
    return _asset_target(project, name, "screens")


def _screenshot_path(value: str) -> Path:
    roots = [root.expanduser().resolve() for root in (output_dir(), flows_dir())]
    candidate = Path(value).expanduser()
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        # 相对路径先按 output、再按 flows 解析，谁存在用谁。
        resolved = None
        for root in roots:
            probe = (root / candidate).resolve()
            if probe.is_file():
                resolved = probe
                break
        if resolved is None:
            resolved = (roots[0] / candidate).resolve()
    if not any(root in resolved.parents for root in roots):
        raise ValueError(f"截图路径必须位于 output 或 flows 目录内：{value}")
    if resolved.suffix.lower() != ".png":
        raise ValueError(f"截图必须是 PNG：{value}")
    if not resolved.is_file():
        raise ValueError(f"截图不存在：{value}")
    return resolved


@mcp.tool()
def capture_screen(serial: str, path: str | None = None) -> dict:
    """截取指定设备屏幕。默认保存到 output/；传 path 时保存到 flows/ 目录内，
    用作流程参考图（必须 .png，例如 "starwars/screens/main.png"）。"""
    target = _flow_asset_path(path) if path else output_dir() / f"{_safe_serial(serial)}.png"
    return {"serial": serial, "status": "success", "path": str(capture_screenshot(serial, target))}


@mcp.tool()
def ocr_image(path: str, region: list[int] | None = None) -> dict:
    """识别本地图片中的文字，返回文本、置信度和坐标框；
    region=[x, y, w, h] 限定识别区域。"""
    return _predict(path, region=normalize_region(region))


@mcp.tool()
def ocr_device(serial: str, region: list[int] | None = None) -> dict:
    """截取指定设备屏幕并识别文字；region=[x, y, w, h] 限定识别区域。"""
    parsed_region = normalize_region(region)
    target = output_dir() / f"{_safe_serial(serial)}.png"
    return _predict(
        capture_screenshot(serial, target),
        device={"serial": serial},
        region=parsed_region,
    )


@mcp.tool()
def ocr_batch(serials: list[str], region: list[int] | None = None) -> dict:
    """提交多设备截图+识别任务，返回任务 ID 列表；region=[x, y, w, h] 限定识别区域。"""
    parsed_region = normalize_region(region)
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
        region=normalize_region(region),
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


FLOW_GUIDE = """\
EmuLens 流程 YAML 速查（完整说明见仓库 docs/flows.md）。

顶层字段：
- name：必填
- steps：必填，非空列表
- resolution：[width, height] 坐标基准，默认 [720, 1280]；tap/swipe 坐标按它编写，\
运行时按设备分辨率缩放
- serial：可选，run_flow 未传 serial 时使用
- defaults：{timeout: 15, interval: 1.0}，轮询类动作的默认超时与间隔
- screens：参考截图缓存配置 {dir: "screens", match_distance?, band_distance?}

变量：字符串值中的 {name} 会被替换；内置 {serial}；run_flow 的 variables 参数覆盖同名变量。

动作（17 个；wait_text/wait_gone/assert_text/tap_text 支持 region、mode、cache 等识别参数）：
- wait_text：{keyword, timeout?, interval?, mode?, ignore_case?, min_confidence?, region?, cache?} \
轮询 OCR 直到文本出现
- wait_gone：参数同 wait_text，轮询直到文本消失
- assert_text：参数同 wait_text，出现即通过，超时报断言失败
- tap_text：参数同 wait_text，出现后点击第一个匹配中心
- tap：{x, y, when_text?} 按 resolution 基准坐标点击；\
when_text 仅当该文本存在时执行，否则该步 skipped
- tap_any：{conditions: [{when_text, x, y, region?, mode?, ignore_case?, min_confidence?}]} \
只截图 1 次、OCR 1 次，按顺序匹配各条件，点第一个命中的 x,y（按 resolution 缩放）；\
region 只限制该条件的匹配范围；都不中返回 skipped，适合「多弹窗轮流出现」的场景
- swipe：{from: [x, y], to: [x, y], duration_ms?} 滑动，duration_ms 默认 300
- type_text：{text} 输入文本；非 ASCII 需要设备安装并启用 ADBKeyboard
- keyevent：{key} back/home/enter/menu/tab 或 Android keycode
- clear_text：{count?} 光标移到末尾后删除 count 个字符，默认 32
- launch_app：{package} 按包名启动应用
- screenshot：{path?} 截图，默认保存到报告目录
- sleep：{seconds} 固定等待
- flow：{path, variables?} 嵌套执行子流程，相对路径基于当前流程文件所在目录
- repeat：{times, steps, interval?, while_text?, while_gone_text?} 重复子步骤；\
while_text 存在 / while_gone_text 不存在时才执行该轮；嵌套步骤支持 optional
- wait_image：{template, threshold?, timeout?, interval?} 轮询截图做模板匹配，直到图标出现；\
template 相对当前流程文件目录解析，建议放同目录 templates/ 下
- tap_image：参数同 wait_image，出现后点击匹配中心；未出现则超时报错

通用可选字段：
- region：[x, y, w, h] 只识别该屏幕区域；固定 HUD/按钮用它显著提速并减少误匹配
- cache：false 对该步禁用屏幕参考缓存（默认启用）
- optional：true 时该步失败记为 skipped 并继续；顶层步骤与 repeat 的嵌套步骤都支持
- mode：contains（默认）/ exact / fuzzy（相似度阈值 0.6）
- when_text：tap 与 tap_any 的条件内使用；repeat 用 while_text

示例：
name: demo
resolution: [720, 1280]
steps:
  - action: launch_app
    package: com.example.game
  - action: wait_text
    keyword: 进入游戏
    timeout: 30
    region: [0, 700, 720, 300]
  - action: tap_text
    keyword: 进入游戏
  - action: wait_image
    template: templates/close-x.png
    timeout: 5
  - action: tap_image
    template: templates/close-x.png
  - action: repeat
    times: 3
    steps:
      - action: swipe
        from: [360, 1000]
        to: [360, 400]

参考截图缓存（可选，大幅提速）：
- 流程目录下建 screens/，每个稳定界面一张 PNG（按界面命名，如 main.png、task-panel.png），
  流程顶层加 screens: {dir: screens}
- 截图：用户确认后调用 capture_screen(serial, path="<项目>/screens/main.png")；
  路径必须在 flows/ 内且以 .png 结尾
- 首次命中会 OCR 参考图并生成同名 .json 侧车；替换 PNG 后自动重算；弹窗/过渡界面不要添加
- 候选来源：报告里 screenshot 步骤的 detail.path；确认后用
  promote_screen_reference(路径, "<项目>", "<名称>") 复制
- 只有界面已不在设备上且没有留存截图时，才导航到该界面用 capture_screen(serial, path=...) 现截
- 值不值得加：同一画面被多个步骤/多次运行命中（全屏或大区域识别）才加；
  只出现一次、转场帧、随机弹窗不要加
- 加完连跑两次，热跑看报告 screen_cache.hits/misses 与耗时；miss 多再调 match_distance/band_distance

图标模板（无文字 UI）：
- 流程同目录建 templates/，用 crop_screenshot(截图路径, [x, y, w, h], "<项目>", "<名称>")
  从截图裁出；模板与设备截图分辨率绑定
- wait_image/tap_image 的 template 相对当前流程文件目录解析；threshold 默认 0.8，
  轮询超时用 timeout/interval（默认继承 defaults）

写入用 write_flow（会校验），执行用 run_flow(path, serial, variables?)；path 相对 flows/ 库解析。"""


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
def flow_guide() -> str:
    """返回流程 YAML 的写法速查：顶层字段、全部动作与参数、region/cache 等可选字段和示例。
    编写或修改流程前先调用本工具，不需要访问仓库文档。"""
    return FLOW_GUIDE


@mcp.tool()
def promote_screen_reference(source: str, project: str, name: str) -> dict:
    """把 output 中的截图复制为流程参考图（flows/<project>/screens/<name>.png）。
    只复制文件：不改流程 YAML、不生成侧车；替换同名 PNG 后侧车按哈希自动重算。
    调用前先确认画面稳定且会被反复命中，并已征得用户同意。"""
    origin = _output_asset_path(source)
    target = _reference_target(project, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    replaced = target.exists()
    target.write_bytes(origin.read_bytes())
    return {"source": str(origin), "path": str(target), "replaced": replaced}


@mcp.tool()
def read_screenshot(path: str) -> Image:
    """读取 output 或 flows 目录下的 PNG 截图并返回图片本身（不是文字）。
    用于查看界面、挑选参考图或排查流程失败；相对路径先按 output、再按 flows 解析。"""
    return Image(path=_screenshot_path(path))


@mcp.tool()
def find_image(serial: str, template: str, threshold: float = 0.8) -> dict:
    """在设备当前画面中查找模板图片（图标、按钮），返回最佳匹配的位置与置信度。
    template 是 flows/ 内的 PNG，相对路径按 flows/ 解析；未命中时 found=false。
    threshold 为 0–1 的相似度阈值，默认 0.8。"""
    validate_threshold(threshold)
    source = _template_path(template)
    target = output_dir() / f"{_safe_serial(serial)}.png"
    screenshot = capture_screenshot(serial, target)
    match = match_template(screenshot, source, threshold)
    result = {
        "serial": serial,
        "template": str(source),
        "threshold": threshold,
        "found": match is not None,
        "screenshot": str(screenshot),
    }
    if match is not None:
        result["match"] = match
    return result


@mcp.tool()
def tap_image(serial: str, template: str, threshold: float = 0.8) -> dict:
    """截图并用模板匹配定位图标，点击最佳匹配的中心；未命中时报错。
    template 是 flows/ 内的 PNG，相对路径按 flows/ 解析。"""
    result = find_image(serial, template, threshold)
    match = result.get("match")
    if match is None:
        raise RuntimeError(f"未找到图片：{template}（阈值 {threshold}）")
    x, y = match["center"]
    adb_tap(serial, x, y)
    return {
        "serial": serial,
        "template": result["template"],
        "confidence": match["confidence"],
        "x": x,
        "y": y,
        "screenshot": result["screenshot"],
        "status": "success",
    }


@mcp.tool()
def crop_screenshot(
    source: str,
    region: list[int] | str,
    project: str,
    name: str,
) -> dict:
    """从 output/ 或 flows/ 的截图裁出模板图，保存为
    flows/<project>/templates/<name>.png。只裁剪保存：不改流程 YAML、不生成侧车。
    region 支持 [x, y, w, h] 或 "x,y,w,h"；越界或宽高为 0 时报错。"""
    origin = _screenshot_path(source)
    image = load_image(origin)
    x, y, width, height = normalize_region(region)
    image_height, image_width = image.shape[:2]
    if width <= 0 or height <= 0:
        raise ValueError(f"裁剪区域宽高必须大于 0：{region}")
    if x < 0 or y < 0 or x + width > image_width or y + height > image_height:
        raise ValueError(
            f"裁剪区域超出图片范围：{region}（图片 {image_width}x{image_height}）"
        )
    target = _asset_target(project, name, "templates")
    replaced = target.exists()
    save_image(image[y : y + height, x : x + width], target)
    return {
        "source": str(origin),
        "path": str(target),
        "region": [x, y, width, height],
        "replaced": replaced,
    }


@mcp.tool()
def run_flow(path: str, serial: str, variables: dict[str, str] | None = None) -> dict:
    """执行声明式 YAML 流程文件，返回每步状态、耗时与报告路径。
    path 相对 flows 库（EMULENS_FLOWS_DIR）解析，也接受 flows/ 内的绝对路径。"""
    return run_flow_file(resolve_flow_path(path), serial=serial, variables=variables)


@mcp.tool()
def submit_flow(
    path: str, serial: str, variables: dict[str, str] | None = None
) -> dict:
    """把流程提交到后台执行并立即返回任务 ID，用 get_task_status 轮询结果。
    长流程（可能超过 MCP 调用超时）用本工具；短流程可直接 run_flow。
    path 相对 flows 库（EMULENS_FLOWS_DIR）解析。"""
    resolved = resolve_flow_path(path)
    if not resolved.is_file():
        raise FlowError(f"流程文件不存在：{resolved}")
    task_id = get_scheduler().submit(
        "flow",
        lambda: run_flow_file(resolved, serial=serial, variables=variables),
        device={"serial": serial},
        max_retries=0,
    )
    return {"status": "queued", "task_id": task_id}


@mcp.tool()
def get_task_status(task_id: str) -> dict:
    """查询任务状态与结果（task_id 由 ocr_batch 或 submit_flow 返回）。"""
    return get_scheduler().get(task_id)


@mcp.tool()
def cancel_task(task_id: str) -> dict:
    """取消后台任务（task_id 由 submit_flow 或 ocr_batch 返回）。
    排队中的任务立即取消；运行中的任务在当前步骤结束后停止（协作式，不杀线程）。"""
    scheduler = get_scheduler()
    cancelled = scheduler.cancel(task_id)
    return {
        "task_id": task_id,
        "cancelled": cancelled,
        "status": scheduler.get(task_id)["status"],
    }


def main() -> None:
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()