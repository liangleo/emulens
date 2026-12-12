# 图片模板匹配设计（find_image / tap_image / crop_screenshot）

日期:2026-12-12
状态:待确认

## 目标

让 agent 能定位并点击**没有文字**的 UI 元素（图标按钮、图片入口），补上 OCR 只能按文字操作的缺口，并把模板的制作也留在 MCP 内，形成「截图 → 看图 → 裁模板 → 定位/点击」的自助闭环。

## 非目标

- 多尺度 / 旋转 / 透视不变匹配（v1 只做原尺寸）
- 颜色通道匹配、掩膜匹配
- 流程 DSL 的 `wait_image` / `tap_image` 动作（验证 MCP 工具后再加）
- 模板库的列举、删除、自动晋升
- 自动调阈值

## 方案与取舍

**A. 灰度 `cv2.matchTemplate` + `TM_CCOEFF_NORMED`（选定）**
OpenCV 已是依赖，无新库；1080×2400 全屏对 ~100×100 模板约十几到几十毫秒；阈值语义直观（0–1 的归一化相关度）。限制是模板与设备同分辨率、不支持旋转。

**B. ORB/SIFT 特征点匹配**
对缩放、旋转不敏感，但扁平 UI（纯色块、简单图标）特征点稀少，匹配不稳定，且“置信度”难以映射成直观阈值。与当前需求不匹配，弃用。

**C. 多尺度金字塔 `matchTemplate`**
解决跨分辨率，但计算量约为单尺度 5–10 倍，当前设备分辨率固定，属于没有需求就付的成本。等真的出现第二种分辨率再加 `scales` 参数。

## 接口

### `find_image(serial, template, threshold=0.8) -> dict`

- 截图保存到 `output/<serial>.png`（与 `ocr_device` 一致），返回截图路径便于 `read_screenshot` 复核
- `template`：`flows/` 内的 PNG（相对路径按 `flows/` 解析，允许库内绝对路径），必须存在
- `threshold`：`0 < threshold <= 1`，否则中文 `ValueError`
- 返回：
  ```json
  {"serial": "...", "template": "...", "threshold": 0.8,
   "found": true, "screenshot": "...",
   "match": {"confidence": 0.97, "bbox": [x, y, w, h], "center": [cx, cy]}}
  ```
  未命中时 `found: false` 且无 `match`（不是错误，由调用方决定后续）

### `tap_image(serial, template, threshold=0.8) -> dict`

截图 → 匹配 → 点击最佳匹配中心 → 返回 `{serial, template, confidence, x, y, screenshot, status}`。
未命中抛 `RuntimeError("未找到图片：<template>（阈值 0.8）")`，与 `tap_text` 的「未找到文本」风格一致。

### `crop_screenshot(source, region, project, name) -> dict`

- `source`：`output/` 或 `flows/` 内的 PNG，解析规则复用 `read_screenshot`（相对路径先 output 再 flows）
- `region`：`[x, y, w, h]` 或 `"x,y,w,h"`，复用 `normalize_region`；越界或宽高为 0 时报中文错误
- 输出：`flows/<project>/templates/<name>.png`（`name` 同 `promote_screen_reference`，只允许文件名）
- 返回 `{source, path, region, replaced}`
- 只裁剪保存：不改流程 YAML、不生成侧车

## 实现要点

- 新模块 `src/emulens/vision/template.py`：`match_template(image_path, template_path, threshold)`，用 `image_processor.load_image` 读图、`cv2.cvtColor` 转灰度、`cv2.matchTemplate` + `cv2.minMaxLoc`；一致性错误都抛中文 `ValueError`
- 模板比截图大、模板是纯色（灰度标准差 ≈ 0，`CCOEFF_NORMED` 退化）时直接报错，不做猜测
- MCP 层只做参数校验、路径限制、截图与点击编排；算法全部在 `vision/template.py`
- `crop_screenshot` 用 `image_processor.load_image/save_image`，颜色不变
- 路径工具复用：模板路径与裁剪目标都限制在 `flows/` 内（与 `capture_screen` 的 `screens/` 约束同一套校验思路）

## 文档与指令

- MCP `instructions` 增加一句：图标类元素用 `find_image`/`tap_image`，模板先用 `crop_screenshot` 从截图裁出
- `docs/mcp.md` 工具表新增三行；`docs/flows.md` 暂不改（流程动作不在本期）
- `AGENTS.md` 工具列表、两个 README 的工具数（23 → 26）、`CHANGELOG.md` Unreleased

## 测试

- 单元（新 `tests/unit/test_template.py`）：合成图上找到已知位置的色块、位置正确、confidence 接近 1；低于阈值返回 None；模板大于截图报错；纯色模板报错
- MCP 单元测试：`find_image`/`tap_image` 委托与返回结构（mock 截图与 `tap`）；阈值、模板路径（越界、非 PNG、不存在）校验；`crop_screenshot` 裁出的像素与源图一致、覆盖标记、非法区域
- 真机验证：在现有截图里裁一个图标模板 → 对当前设备截图 `find_image` 命中 → `tap_image` 点击后界面有预期变化

## 风险

- 模板与设备分辨率绑定，换分辨率即失效：文档明确写出，后续需要时再加多尺度
- 动态元素（动画、随机弹窗）不适合做模板：文档沿用「稳定界面才做参考图」的决策清单
- 纯色/极简图标匹配可能误命中多处：v1 只返回最佳位置，用户可收紧阈值或加 `region` 参数（本期不加 region，等有需求再扩）