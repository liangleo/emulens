# AGENTS.md

本地 PaddleOCR 3.8 服务 + ADB 截图工具，面向 Android 模拟器自动化。macOS Apple Silicon / Python 3.12 / uv。完整用法见 [README.md](README.md)。

## 命令

```bash
uv sync                                            # 安装依赖与 editable 包（Python 3.12）
uv run emulens-ocr tests/fixtures/test.png          # 本地图片识别，结果写入 output/
uv run emulens-adb --list                          # 列出 ADB 设备
uv run emulens-adb --info 127.0.0.1:5561       # 设备型号/分辨率/Android 版本
uv run emulens-adb --serial emulator-5554 --output output/screenshot.png
uv run emulens-adb --all                           # 截图所有在线设备到 output/captures/
uv run emulens-adb --all -v                        # 同上，输出每台设备的截图日志（含耗时）
uv run emulens-server                              # FastAPI 服务，127.0.0.1:8000
uv run emulens-flow <flow.yaml> --serial <serial>  # 执行声明式 YAML 流程，报告写入 output/flows/
uv run emulens-mcp                                 # MCP stdio 服务（.mcp.json 已注册）
uv run python scripts/benchmark.py                 # 多设备批量 OCR 基准，写 output/benchmark.json
uv run pytest                                      # 单元测试（mock 模型与 adb）
EMULENS_RUN_OCR=1 uv run pytest -m integration    # 仅真实模型 OCR 冒烟测试
EMULENS_RUN_ADB=1 uv run pytest -m integration    # 仅真机输入动作冒烟测试（需在线设备）
uv run ruff check .                                # lint（ruff 为 dev 依赖）
```

测试用 `uv run pytest`；CI 在 `.github/workflows/ci.yml`（ruff + pytest），打 `v*` 标签触发 `.github/workflows/release.yml` 构建并发布 GitHub Release。远程仓库为 `origin`（github.com/liangleo/emulens），默认分支 `main`。不要为改动补建脚手架，除非明确要求。

## 代码地图

- `src/emulens/ocr/engine.py` — 核心。`OCREngine` 接受可插拔 Provider，全局单例 `get_ocr_engine()` 被 CLI 与 HTTP/MCP 共用。`predict()` 返回 ROADMAP §5 的标准结构：`{task_id, device, image{width,height,path}, ocr{engine, init_duration_ms, duration_ms, text_count, items[{text,confidence,bbox,center}]}, status, created_at}`。
- `src/emulens/ocr/providers/` — `base.py` 定义 `OCRProvider` Protocol 与 `TextItem`；`paddleocr_provider.py` 负责 PaddleOCR 3.x 懒加载与结果归一化。
- `src/emulens/ocr_server.py` — FastAPI：健康/设备/截图/OCR/批量/任务接口；统一错误结构；`main()` 供 `emulens-server` 入口。
- `src/emulens/mcp_server.py` — MCP stdio 服务（FastMCP），工具：`list_devices`、`get_device_info`、`capture_screen`、`ocr_image`、`ocr_device`、`ocr_batch`、`find_text`、`find_text_coordinates`、`tap`、`tap_text`、`swipe`、`type_text`、`keyevent`、`clear_text`、`launch_app`、`run_flow`、`list_flows`、`read_flow`、`write_flow`、`flow_guide`、`promote_screen_reference`、`read_screenshot`、`find_image`、`tap_image`、`crop_screenshot`、`submit_flow`、`get_task_status`、`cancel_task`。
- `src/emulens/adb_capture.py` — subprocess 调 `adb`；设备列表、设备信息解析、单/批量截图、PNG 魔数校验；批量截图逐台记录成功/失败与耗时到 `emulens.adb` logger；`main()` 供 `emulens-adb` 入口。
- `src/emulens/cli.py` — `emulens-ocr` 入口。
- `src/emulens/emulator_manager.py` — 在线过滤、serial 校验、`info()` 与 `capture_many()` 组合。
- `src/emulens/adb_input.py` — 输入操作：`tap`、`swipe`、`type_text`（ASCII 走 `input text`，非 ASCII 需 ADBKeyboard）、`keyevent`；`tap_text` 截图→识别→定位→点击首个匹配中心，未找到抛 `RuntimeError("未找到文本：...")`。
- `src/emulens/flows/` — 声明式 YAML 流程：`runner.py`（解析/校验/变量替换/执行/报告）、`store.py`（`flows/` 库的 list/read/write，写入前校验且限制目录；`flows/` 内容不提交，模板在 `examples/flows/`）、`screen_cache.py`（参考截图双哈希匹配 + 懒加载 OCR 侧车）、`cli.py` 供 `emulens-flow` 入口。动作见 `docs/flows.md`。
- `src/emulens/scheduler/` — `TaskScheduler`（有界队列、worker 数由 `EMULENS_WORKERS` 配置、按设备锁串行、状态/重试/统计）；`operations.py` 提供 `submit_ocr`、`submit_device_ocr`、`submit_batch`。
- `src/emulens/vision/text_locator.py` — `find_text`（contains/exact/fuzzy）、`find_text_center`、`sort_text_items`；区域识别用 `predict(region=(x,y,w,h))`。`src/emulens/vision/region.py` 的 `normalize_region()` 统一解析 `x,y,w,h` 字符串或序列。`src/emulens/vision/template.py` 负责灰度模板匹配（`match_template`、`validate_threshold`），MCP `find_image`/`tap_image` 与 `crop_screenshot` 基于它。
- `src/emulens/sdk.py` — `EmuLens` SDK：设备、截图、OCR、定位、批量任务。
- `examples/` — SDK 与 HTTP 客户端示例。
- `scripts/benchmark.py` — 5 设备批量 OCR 基准，输出 `output/benchmark.json`。
- `src/emulens/image_processor.py` — OpenCV 读图/降采样/保存，OCR 主流程已用于获取尺寸与超大图预处理。
- `tests/` — `unit/` 为 mock 单元测试；`integration/` 按需设置 `EMULENS_RUN_OCR=1`（OCR）或 `EMULENS_RUN_ADB=1`（真机输入）；`fixtures/test.png` 为样例图。
- `docs/architecture.md` — 分层、模块边界、数据流、并发模型与扩展点；`docs/installation.md`、`docs/troubleshooting.md` 为安装与排障；`docs/flows.md` 为 YAML 流程格式与动作。

## 开发流程（superpowers）

所有功能/模块改动按以下流程，过程文档不随实现进度提交：

1. **头脑风暴**：新功能或行为变更先明确目标、方案与取舍（`superpowers:brainstorming`）。
2. **设计文档**：写入 `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`，经用户确认后实施。
3. **计划**：多步骤任务使用 `superpowers:writing-plans`，计划写入 `docs/superpowers/plans/YYYY-MM-DD-<topic>.md`。
4. **TDD**：先写失败测试，再写最小实现，绿色后重构；禁止先写实现后补测试。
5. **验证**：`uv run pytest`；涉及 OCR 改动再加 `EMULENS_RUN_OCR=1 uv run pytest -m integration`；`uv run ruff check .`。
6. **提交**：全部验收通过后，统一同步设计文档并一次性提交。

小改动（typo、纯文档、依赖升级）可跳过 1–3，仍须跑相应验证。

## 约定

- 所有模块使用 `from __future__ import annotations`，路径统一 `pathlib.Path`。
- 面向上层的错误信息与 CLI 输出用中文，代码标识符用英文。
- 生成物只写 `output/`（JSON、截图、可视化 PNG）；`models/` 仅存放可选的项目级模型，当前为空。所有入口（CLI、MCP、HTTP、SDK、流程）的输出根目录统一走 `emulens.config.output_dir()`，可用 `EMULENS_OUTPUT_DIR` 覆盖（流程库用 `EMULENS_FLOWS_DIR`）。
- 新增功能走 console script 入口（`pyproject.toml` 的 `[project.scripts]`），根目录只保留项目级配置。
- 新增图片处理逻辑优先复用 `src/emulens/image_processor.py`，不要重复实现读图/缩放。
- OCR 结果对外只暴露 `predict()` 的标准结构；字段命名遵循 `confidence`/`bbox`/`center`/`*_ms`，不要退回旧的 `score`/`box`/`elapsed_seconds`。

## 陷阱

- PaddleOCR 3.x API 用 `predict()` 和结果对象的 `.json`，不是 2.x 的 `.ocr()` / 返回列表。归一化在 `PaddleOCRProvider`，改解析逻辑时保持标准结果 schema。
- 默认超过 1920px 的图片会先降采样再 OCR（`EMULENS_MAX_IMAGE_SIZE` 可配，`0` 关闭），`bbox`/`center` 会按比例映射回原图坐标；临时文件在 `finally` 中删除。
- OCR Provider 由 `EMULENS_OCR_PROVIDER` 选择（默认 `paddleocr`，通过 `emulens.ocr.providers.create_provider` 注册表创建）；`remote` 会把截图 POST 到 `EMULENS_OCR_URL`（默认 `http://127.0.0.1:8000`）的 `/ocr`，用于多进程共享一份模型。不要给 `emulens-server` 自身设置 `remote`，会自我调用。
- 首次识别会触发模型下载/初始化，可能很慢；这是懒加载，不是 bug。
- 模型目录仅在设置了 `PADDLE_OCR_DET_MODEL_DIR` / `PADDLE_OCR_REC_MODEL_DIR` 且目录完整时才传入，否则走 PaddleX 默认缓存（`~/.paddlex/official_models/`）。
- 模型档位由 `PADDLE_OCR_DET_MODEL_NAME` / `PADDLE_OCR_REC_MODEL_NAME` 选择，默认 medium；small 约 2.7× 提速但有少量误读，tiny 会漏关键文本。
- `adb` 必须在 `PATH` 中；`EMULENS_WORKERS>1` 时不同设备任务并行，同一设备由调度器设备锁串行；`OCREngine.predict` 持锁保证单个 PaddleOCR predictor 不被并发调用，不要绕过 `get_ocr_engine()` 自行并发推理。
- 批量截图逐台执行并捕获异常，单台离线只影响该项结果；截图写入 `output/captures/`。
- 服务上传图片会落到临时文件并在 `finally` 中删除；`/ocr/capture` 的截图保留在 `output/`。
- 模板匹配按原尺寸比较：模板图与设备截图分辨率绑定，换分辨率会失配；纯色模板/纯色截图不会命中；模板图放 `flows/<项目>/templates/`。