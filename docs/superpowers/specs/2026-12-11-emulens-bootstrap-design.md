# EmuLens 项目初始化与目录重构设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

项目从一次性 PaddleOCR 脚本演变为长期维护的开源工具。根目录混放 `setup.sh`、`test_ocr.py`、`test.png`，包名 `paddleocr-emulator` 与仓库 `emulens` 不一致，无法作为可安装包发布。

## 目标

- 包名统一为 `emulens`，采用 src 布局并可 `uv sync` 安装。
- 提供 console scripts：`emulens-ocr`、`emulens-adb`、`emulens-server`、`emulens-mcp`。
- 根目录只保留项目级配置；脚本、样例、测试各归其位。
- 建立 pytest 测试结构（单元 + 集成）。
- 更新 README/AGENTS，作为后续开发的基线。

## 非目标

- 一次拆出 `core/`、`device/`、`vision/` 等子包（仅在有里程碑需要时增加）。
- CI、发布流水线、PyPI 打包发布。
- 多设备与任务调度。

## 约束

- 现有模块逻辑不改写，只移动与改导入，减少无谓 diff。
- 保持 macOS Apple Silicon / Python 3.12 / uv。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. src 布局 + `src/emulens/` | 标准可安装布局，防止误导入源码 | **选用** |
| B. 扁平 `emulens/` 包 | 少一层目录 | 拒绝：缺少 src 布局的隔离 |
| C. 保留根目录脚本 | 改动最小 | 拒绝：不满足长期维护与发布 |

## 已定决策

- `pyproject.toml`：`name = "emulens"`，hatchling 构建，`source.scripts` 注册入口，pytest 与 integration marker。
- `setup.sh` → `scripts/setup.sh`；`test_ocr.py` → `src/emulens/cli.py`（图片参数改为必填）。
- `test.png` → `tests/fixtures/test.png`，同时作为文档样例。
- 测试分为 `tests/unit/`（mock 模型与 adb）与 `tests/integration/`（`EMULENS_RUN_OCR=1` 才运行）。
- `.mcp.json` 改为 `uv run emulens-mcp`。

## 留给实现者

- 目录按 ROADMAP 里程碑逐步演进；新增入口必须走 console script，不回到根目录脚本。