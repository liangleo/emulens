# EmuLens OCR Core（Milestone 1）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

建立稳定的 OCR 核心：统一结果结构、可替换的识别引擎、可控的图片预处理与可统计的耗时。原实现直接透传 PaddleOCR 结果，字段为 `score`/`box`/`elapsed_seconds` 且夹带 `raw`，与 ROADMAP §5 的标准模型不一致，越晚改代价越大。

## 目标

- `predict()` 输出 ROADMAP §5 标准结构：`task_id`、`device`、`image{width,height,path}`、`ocr{engine, init_duration_ms, duration_ms, text_count, items[{text,confidence,bbox,center}]}`、`status`、`created_at`。
- 引入 `OCRProvider` Protocol 与 `PaddleOCRProvider`，业务入口不绑定 PaddleOCR。
- 超大图降采样，坐标映射回原图。
- 支持 `min_confidence` 过滤与 `task_id`/`device` 透传。
- 单元测试覆盖引擎、Provider、预处理；真实模型测试单独开启。

## 非目标

- 多 Provider 运行时选择配置。
- 异步任务、批量和多设备调度。
- 图标/模板匹配与 UI 语义（Milestone 5）。

## 约束

- 坐标以原图左上角为原点，单位像素；耗时统一毫秒。
- 不引入新依赖（复用 OpenCV、标准库 uuid/datetime/tempfile）。
- 单进程 CPU 推理；推理并发安全不在本阶段解决。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. Engine 编排 + Provider 归一化 | Engine 负责校验/预处理/计时/过滤/组装；Provider 只负责模型与结果归一化 | **选用**：边界清晰，便于替换引擎 |
| B. Provider 直接返回标准结果 | 计时与 task 元数据下沉到 Provider | 拒绝：每个 Provider 重复实现，易漂移 |
| C. 不做抽象，保持单文件 | 改动最小 | 拒绝：与 ROADMAP 可插拔目标冲突 |

## 已定决策

- `TextItem(text, confidence, bbox)` 为 Provider 输出；`None` 表示缺失字段，置信度过滤时 `None` 保留。
- `center` 为 bbox 四点均值四舍五入取整；bbox 默认保留原四点。
- 降采样阈值沿用 `image_processor.resize_if_needed`（1920px），仅缩小不放大；临时 PNG 在 `finally` 删除。
- `duration_ms` 只统计推理；`init_duration_ms` 只在首次调用非零。
- `task_id` 未传入时生成 `task-` + uuid4 前 12 位；`created_at` 为本地时区 ISO 8601。
- 结果路径为原图绝对路径；`images` 尺寸取原图。
- CLI、HTTP、MCP 全部改用新结构，字段命名不再回退。

## 权衡与已知限制

- 原图会被 cv2 与 PaddleOCR 各读一次，换取尺寸与预处理能力；如需优化可复用解码结果。
- 未对 `recognize()` 加锁，FastAPI 线程池下并发请求可能同时推理；在 Milestone 3 队列中解决。
- 仅支持单页图片；多页 PDF 的结果合并未定义。

## 留给实现者

- Provider 选择配置、并发模型与结果缓存分别在 Milestone 1 后续/3 决定。