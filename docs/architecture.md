# EmuLens 架构设计

> 本文描述技术结构、模块边界与数据流。功能规划与里程碑见 [ROADMAP.md](../ROADMAP.md)；使用方式见 [README.md](../README.md)。

## 1. 总体分层

![EmuLens 系统组件图](diagrams/architecture-component.drawio.svg)

> 图示源文件为 `docs/diagrams/*.drawio.svg`，可用 draw.io 直接打开编辑。

原则：上层入口只依赖 `emulens.ocr.get_ocr_engine()` 与 `emulens.adb_capture`、`emulens.adb_input` 的公开函数；OCR 引擎不感知 HTTP/MCP/CLI；Provider 不感知业务入口。

## 2. 模块职责

| 模块 | 路径 | 职责 | 允许依赖 |
|---|---|---|---|
| OCR 引擎 | `src/emulens/ocr/engine.py` | 输入校验、读图取尺寸、超大图降采样、计时、置信度过滤、坐标还原、标准结果组装、单例 | providers、image_processor |
| Provider 契约 | `src/emulens/ocr/providers/base.py` | `OCRProvider` Protocol、`TextItem` 数据类 | 标准库 |
| PaddleOCR Provider | `src/emulens/ocr/providers/paddleocr_provider.py` | 模型懒加载、模型目录环境变量、3.x 结果归一化 | paddleocr、base |
| 图片处理 | `src/emulens/image_processor.py` | OpenCV 读图、等比降采样、保存 | cv2 |
| ADB | `src/emulens/adb_capture.py` | 设备列表、设备信息（型号/分辨率/Android 版本）、单/批量截图、PNG 魔数校验、超时与错误翻译 | subprocess |
| 输入操作 | `src/emulens/adb_input.py` | 坐标点击、滑动、文本输入、按键、按识别文本定位并点击 | adb_capture、ocr、text_locator |
| 流程引擎 | `src/emulens/flows/` | YAML 解析与校验、变量替换、步骤执行、报告与失败截图；流程库 list/read/write | adb_input、adb_capture、ocr、text_locator、pyyaml |
| 设备管理 | `src/emulens/emulator_manager.py` | 在线过滤、serial 校验的薄封装 | adb_capture |
| 调度器 | `src/emulens/scheduler/scheduler.py` | 有界队列、worker 数可配置（`EMULENS_WORKERS`）、按设备锁串行、任务状态/重试/统计 | queue、threading |
| 任务操作 | `src/emulens/scheduler/operations.py` | OCR 与截图识别的任务构建 | scheduler、ocr、adb_capture |
| 文本定位 | `src/emulens/vision/text_locator.py` | 关键词查找（contains/exact/fuzzy）、中心点、阅读顺序排序 | 标准库 |
| 模板匹配 | `src/emulens/vision/template.py` | 灰度 `matchTemplate`、阈值校验、最佳匹配 bbox/center | cv2、image_processor |
| CLI | `src/emulens/cli.py` | `emulens-ocr` 入口 | ocr |
| HTTP API | `src/emulens/ocr_server.py` | 健康、设备、截图、OCR、批量与异步任务；统一错误结构 | ocr、scheduler、adb_capture、fastapi |
| MCP | `src/emulens/mcp_server.py` | 设备、截图、OCR、文本/图片定位、点击、滑动、输入、按键、清空、启动与流程共 28 个工具 | ocr、adb_capture、adb_input、scheduler、mcp |

依赖规则：

- `image_processor` 与 `adb_capture` 不依赖 OCR 相关模块；`adb_input` 是唯一同时依赖 ADB 与 OCR 的视觉动作层。
- `providers` 不依赖 `engine`、`ocr_server`、`mcp_server`。
- 跨层共享的数据结构只有 `TextItem`（provider 输出）和 `predict()` 的标准结果（对外契约）。

## 3. 一次 OCR 请求的数据流

1. 入口收到本地图片路径、HTTP 上传（落临时文件）或 ADB 截图路径。
2. `OCREngine.predict()` 校验文件存在，用 OpenCV 读取原图并记录 `width`/`height`。
3. 若任一边超过 1920px，等比降采样并写入临时 PNG；记录缩放比例。
4. 调用 `provider.initialize()`：首次触发模型加载并计入 `init_duration_ms`，后续调用为 0。
5. `provider.recognize()` 返回 `TextItem` 列表，计入 `duration_ms`。
6. 可选按 `min_confidence` 过滤。
7. bbox 按缩放比例还原到原图坐标，计算四边形中心点 `center`。
8. 删除临时降采样文件，组装标准结果返回。

![OCR 请求时序图](diagrams/architecture-flow.drawio.svg)

失败路径：文件不存在抛 `FileNotFoundError`；模型或推理异常向上抛；HTTP 层转换为 500；ADB 错误统一包装为 `RuntimeError`。

## 4. 标准结果模型

字段定义以 [ROADMAP §5](../ROADMAP.md#5-标准数据结构data-model) 为准，当前实现：

```json
{
  "schema_version": "1.0",
  "task_id": "task-5f2c1a9b7d31",
  "device": null,
  "image": {"width": 1536, "height": 1024, "path": "/abs/screenshot.png"},
  "ocr": {
    "engine": "paddleocr",
    "init_duration_ms": 0.0,
    "duration_ms": 11392.413,
    "text_count": 130,
    "items": [
      {
        "text": "怪物图鉴",
        "confidence": 0.9995,
        "bbox": [[36, 12], [306, 12], [306, 83], [36, 83]],
        "center": [171, 48]
      }
    ]
  },
  "status": "success",
  "created_at": "2026-12-11T10:00:00+08:00"
}
```

约定：

- `schema_version` 当前为 `1.0`；字段不兼容变更时递增。
- 坐标为原图像素，原点左上、X 向右、Y 向下。
- `bbox` 为四点四边形；`center` 为四点均值取整。
- `confidence` 为 0–1 浮点；provider 缺失时可为 `null`。
- 所有耗时统一毫秒；`init_duration_ms` 只在首次初始化时非零。
- `device` 在纯图片识别时为 `null`，截图识别时为 `{"serial": "..."}`。
- 该结构是对外契约，新增字段可向后兼容，重命名需同步 CLI/HTTP/MCP/测试。

错误结构（`status: "error"` 与 `error.code`）见 [ROADMAP §5](../ROADMAP.md#5-标准数据结构data-model)。

## 5. 并发与资源模型

- 单进程、CPU 推理；模型由 `get_ocr_engine()` 全局单例持有。
- 批量任务经 `TaskScheduler` 进入有界队列，worker 数由 `EMULENS_WORKERS` 配置（默认 1）；不同设备并行，同一设备由设备锁串行；队列满时提交直接拒绝。
- 任务状态：`queued → running → success / failed / cancelled`；ADB/运行期错误可重试，输入类错误不重试。
- Provider 初始化使用 double-checked locking，避免重复加载；`OCREngine.predict` 持实例锁串行调用推理，多 worker 共享同一个 predictor 是安全的。
- FastAPI 的同步路由运行在线程池中，并发请求会经引擎锁串行进入推理，不会并发调用 PaddleOCR。
- 降采样临时文件写系统临时目录，`finally` 中删除；单张截图写 `output/`，批量截图写 `output/captures/` 并保留。
- 批量截图逐台执行并捕获异常，单台离线只影响该项结果，不中断其他设备。
- 模型缓存由 PaddleX 管理（`~/.paddlex/official_models/`），项目 `models/` 仅存放可选的本地模型。

## 6. 扩展点

| 扩展点 | 方式 |
|---|---|
| 新 OCR 引擎 | 实现 `OCRProvider`（`name`/`initialized`/`initialize`/`recognize`），注入 `OCREngine(provider=...)` |
| 新入口 | 只调用 `get_ocr_engine().predict()` 或 `adb_capture` 公开函数，并注册 console script |
| 新设备能力 | 扩展 `adb_capture` / `emulator_manager`，保持 ADB 错误统一包装 |
| 新结果字段 | 在 `OCREngine` 组装处添加，同步本文与 ROADMAP §5 |
| 并发/队列 | Milestone 3 引入有界队列，ADB 采集与 OCR 推理解耦；是否多进程由基准测试决定 |

## 7. 测试策略

- 单元测试（`tests/unit/`）：在 Provider 与 `subprocess` 边界注入 fake，不加载模型、不依赖 adb，秒级完成。
- 集成测试（`tests/integration/`）：真实模型 + `tests/fixtures/test.png`，由 `EMULENS_RUN_OCR=1` 显式开启，验证端到端 schema 与稳定文本。
- 新功能遵循 TDD：先写失败测试，再实现最小代码，绿色后重构。

## 8. 目录演进

当前结构：

```
src/emulens/
├── adb_capture.py
├── adb_input.py
├── emulator_manager.py
├── image_processor.py
├── cli.py
├── ocr_server.py
├── mcp_server.py
├── sdk.py
└── ocr/
    ├── engine.py
    └── providers/
        ├── base.py
        └── paddleocr_provider.py
├── scheduler/
│   ├── scheduler.py
│   └── operations.py
├── vision/
│   ├── text_locator.py
│   └── template.py
tests/{unit,integration,fixtures}
docs/{architecture.md,diagrams/,superpowers/}
scripts/{setup.sh,benchmark.py}
```

按 ROADMAP 逐步演进，**只在对应里程碑需要时**增加 `core/`、`device/`、`vision/`、`api/`、`mcp/` 等子包，不提前拆分。拆分时保持本文的依赖方向不变。

## 9. 里程碑映射

| 里程碑 | 主要模块 |
|---|---|
| M0 Bootstrap | 包结构、pyproject、测试骨架 |
| M1 OCR Core | `ocr/engine.py`、`ocr/providers/`、`image_processor`、标准结果 |
| M2 ADB | `adb_capture`、`emulator_manager`、设备详情与多设备截图 |
| M3 调度 | `scheduler/`、任务队列、并发控制、性能基准 |
| M4 API | `api/` 拆分、批量与异步任务接口 |
| M5 UI Vision | `vision/text_locator.py`、`region_detector.py` |
| M6 MCP/SDK | `mcp/`、Python SDK、Agent 示例 |

## 10. 目标架构（Milestone 3+）

多设备与异步任务引入后的目标结构。ADB 采集与 OCR 推理解耦；初期使用单个 OCR worker 与有界队列，避免多个 PaddleOCR 实例同时占用内存；并发上限与是否引入多进程由基准测试决定。

![EmuLens 目标架构图](diagrams/architecture-target.drawio.svg)

## 11. 待决策

- Provider 的选择方式（环境变量 vs 配置对象）尚未确定，当前固定 PaddleOCR；ROADMAP M1 已列入配置任务。
- 推理并发模型需在 Milestone 3 基准测试后决定（单 worker 串行 vs 多进程）。