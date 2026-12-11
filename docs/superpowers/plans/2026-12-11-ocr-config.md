# EmuLens OCR Config (M1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 增加 Provider 选择与降采样阈值配置，默认行为不变。

**Architecture:** 新增 `emulens.config` 读取环境变量；Provider 注册表负责实例化；引擎接受可覆盖的 `provider` 与 `max_image_size`。

**Tech Stack:** Python 3.12、dataclasses、pytest。

**Spec:** `docs/superpowers/specs/2026-12-11-ocr-config-design.md`

## Global Constraints

- 不新增依赖；默认 PaddleOCR + 1920px。
- 配置非法时抛 `ValueError`，信息为中文。
- 区域 OCR 与整图使用同一阈值。
- 验证：`uv run pytest`、`uv run ruff check .`。

## Review Focus

- `EMULENS_MAX_IMAGE_SIZE=0`：必须关闭降采样。
- 空白/未知 Provider：报错并列出可用项。
- 非法整数：报错包含原始值，不静默回退。
- 显式构造参数必须覆盖环境变量。
- 环境变量不存在时行为与当前版本一致。

---

### Task 1: 配置读取

**Files:**
- Create: `src/emulens/config.py`
- Test: `tests/unit/test_config.py`

**Interfaces:**
- Produces: `Settings(ocr_provider: str = "paddleocr", max_image_size: int = 1920)`；`load_settings(env=None) -> Settings`。

- [x] **Step 1: 写失败测试**

断言默认值；`EMULENS_OCR_PROVIDER=foo`、`EMULENS_MAX_IMAGE_SIZE=640` 覆盖；`abc` 与 `-1` 抛 `ValueError`；空白 Provider 回退默认。

- [x] **Step 2: 实现**

按设计解析；`max_image_size < 0` 报错；`0` 合法。

- [x] **Step 3: 运行**

Run: `uv run pytest tests/unit/test_config.py -q`
Expected: PASS。

### Task 2: Provider 注册表

**Files:**
- Modify: `src/emulens/ocr/providers/__init__.py`
- Test: `tests/unit/test_paddleocr_provider.py`

**Interfaces:**
- Produces: `create_provider(name: str) -> OCRProvider`。

- [x] **Step 1: 写失败测试**

`create_provider("paddleocr")` 返回 `PaddleOCRProvider`；`create_provider("nope")` 抛 `ValueError` 且信息包含可用项。

- [x] **Step 2: 实现并运行**

Run: `uv run pytest tests/unit/test_paddleocr_provider.py -q`
Expected: PASS。

### Task 3: 引擎接入配置

**Files:**
- Modify: `src/emulens/ocr/engine.py`
- Test: `tests/unit/test_ocr_engine.py`

**Interfaces:**
- Produces: `OCREngine(provider=None, max_image_size=None)`；阈值同时作用于整图与区域。

- [x] **Step 1: 写失败测试**

`OCREngine(FakeProvider(), max_image_size=100)` 处理 200×100 图片时 Provider 收到 100×50，bbox 按 0.5 还原；`max_image_size=0` 时不产生临时文件；`monkeypatch.setenv("EMULENS_OCR_PROVIDER", "nope")` 时 `OCREngine()` 抛 `ValueError`。

- [x] **Step 2: 实现并运行全量**

Run: `uv run pytest -q && uv run ruff check .`
Expected: 全绿。

### Task 4: 文档

**Files:**
- Modify: `docs/configuration.md`、`AGENTS.md`、`ROADMAP.md`、`CHANGELOG.md`、`README.md`/`README.zh-CN.md`

- [x] **Step 1: 同步配置说明与勾选**

配置文档增加两个环境变量；AGENTS 陷阱更新；ROADMAP 第二批两项勾选；CHANGELOG Unreleased 记录。