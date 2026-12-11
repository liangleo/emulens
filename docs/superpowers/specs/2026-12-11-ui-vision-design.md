# EmuLens UI Vision（Milestone 5）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

把 OCR 从「输出文字」升级为「可定位的 UI 元素」：关键词查找、坐标/边界框、置信度过滤、阅读顺序排序、模糊匹配与区域 OCR。面向自动化脚本与 Agent 的直接使用。

## 目标

- `find_text(items, keyword, *, mode="contains", ignore_case=False, min_confidence=None, threshold=0.6)` 返回匹配项（含 `text`、`confidence`、`bbox`、`center`）。
- `find_text_center(...)` 返回首个匹配中心点或 `None`。
- 匹配模式：`contains`（子串）、`exact`（完全相等）、`fuzzy`（`difflib` 相似度 ≥ threshold）。
- 置信度过滤与阅读顺序排序（按行、再按列）。
- 区域 OCR：`OCREngine.predict(..., region=(x,y,w,h))` 只识别指定区域，坐标仍相对原图。
- HTTP `POST /vision/find`：图片路径 + 关键词，返回匹配列表。

## 非目标

- 图标/模板匹配、UI 状态识别、场景分类（ROADMAP 未来扩展）。
- 文本区域合并（相邻文本拼接）本阶段不做，保留原始逐条结果。
- 设备截图直连 find（M6 通过 MCP 工具组合实现）。

## 约束

- 不引入新依赖；模糊匹配用标准库 `difflib`。
- 坐标单位像素，原点为原图左上角。
- 区域 OCR 的临时文件在 `finally` 删除。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 纯函数定位层 + 引擎区域参数 | 定位逻辑独立于 OCR 引擎，区域裁剪在引擎内 | **选用**：可测试、可复用 |
| B. 只在 HTTP/MCP 层过滤 | 逻辑散落在入口 | 拒绝：重复且难测 |
| C. 引入视觉模型做 UI 检测 | 准确但重 | 拒绝：超出 M5 范围 |

## 已定决策

- `find_text` 接收 `result["ocr"]["items"]` 列表，返回原 item 的子集（不改变字段）。
- `contains` 默认大小写敏感；`ignore_case=True` 时统一 lower 比较。
- `fuzzy` 使用 `SequenceMatcher(None, keyword, text).ratio()`，不做子串模糊。
- 排序：先按 `center[1]` 每 10px 一行，再按 `center[0]`；无 `center` 的条目排在末尾。
- `region=(x, y, w, h)` 必须全为正且在图像范围内，否则 `ValueError`。
- 区域 OCR：先裁剪原图，再按既有 1920px 规则降采样；bbox 先按缩放还原，再平移 `(x, y)`。
- HTTP `/vision/find` 请求体：`{"image_path", "keyword", "mode"?, "ignore_case"?, "min_confidence"?}`。

## 接口

```python
find_text(items, keyword, *, mode="contains", ignore_case=False,
          min_confidence=None, threshold=0.6) -> list[dict]
find_text_center(items, keyword, **kwargs) -> list[int] | None
sort_text_items(items, row_tolerance=10) -> list[dict]
OCREngine.predict(..., region: tuple[int, int, int, int] | None = None)
```

## 留给实现者

- 文本合并、图标检测与设备直连的 find 在后续里程碑按需补充。