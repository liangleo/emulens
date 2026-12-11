# EmuLens Agent & MCP（Milestone 6）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

让 EmuLens 成为 Agent 可直接调用的视觉基础设施：MCP 工具覆盖设备、OCR、批量任务、文字定位；同时提供 Python SDK 与接入示例，形成 v1.0.0。

## 目标

- MCP 工具按 ROADMAP §2.6 命名：`list_devices`、`get_device_info`、`capture_screen`、`ocr_image`、`ocr_device`、`ocr_batch`、`find_text`、`find_text_coordinates`、`get_task_status`。
- Python SDK `EmuLens`：设备、截图、单图/设备 OCR、关键词定位、批量任务与结果。
- 示例：`examples/image_ocr.py`、`single_device.py`、`multi_device.py`（`api_client.py` 已有）。
- 文档：`docs/mcp.md`、`docs/configuration.md`；版本号 1.0.0。
- 单元测试覆盖 SDK 与 MCP 工具清单。

## 非目标

- 远程 MCP 传输/鉴权（stdio 本机）。
- 图标/模板匹配等未来视觉能力。
- 发布 PyPI 与 GitHub Release 自动化。

## 约束

- 不新增依赖。
- 工具返回现有标准结构（OCR 结果、任务 dict、匹配项），不重复定义。
- MCP 工具使用 ROADMAP 目标命名；旧名 `adb_list_devices`、`ocr_capture` 移除。

## 已定决策

- `capture_screen` 写 `output/{safe_serial}.png`，返回 `{serial, status, path}`。
- `ocr_batch` 复用调度器，返回 `{status: "queued", task_ids}`。
- `find_text` / `find_text_coordinates` 对本地图片执行 OCR 后调用 `text_locator`；`find_text_coordinates` 只返回 `center` 列表。
- `get_task_status` 直接返回任务 dict；任务不存在时由 MCP 报工具错误。
- SDK 直接复用 `EmulatorManager`、`OCREngine`、`TaskScheduler` 与 `text_locator`，不引入新的服务层。

## 接口

```python
# MCP tools
list_devices() -> dict          # {"devices": [...]}
get_device_info(serial: str) -> dict
capture_screen(serial: str) -> dict
ocr_image(path: str) -> dict
ocr_device(serial: str) -> dict
ocr_batch(serials: list[str]) -> dict
find_text(path: str, keyword: str, mode: str = "contains",
          ignore_case: bool = False, min_confidence: float | None = None) -> dict
find_text_coordinates(path: str, keyword: str, **kwargs) -> dict  # {"coordinates": [...]}
get_task_status(task_id: str) -> dict

# SDK
EmuLens().devices() / device_info() / capture() / ocr_image() / ocr_device()
         .find_text() / find_text_coordinates()
         .submit_batch() / task_status() / result() / wait()
```

## 留给实现者

- 远程 MCP 传输、PyPI 发布与 GitHub Release 在 v1.0.0 之后按需补充。