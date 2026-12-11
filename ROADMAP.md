# EmuLens — Project Vision & Roadmap

> An Open-Source OCR and Computer Vision Toolkit for Android Emulators.

- **Project Name:** EmuLens
- **Repository:** `emulens`
- **Project Type:** Open-Source Developer Tool
- **Primary Language:** Python
- **Package Manager:** uv
- **OCR Engine:** PaddleOCR
- **Device Interface:** Android Debug Bridge (ADB)
- **API Framework:** FastAPI
- **License:** MIT
- **Initial Platform:** macOS (Apple Silicon)
- **Future Platforms:** Linux, Windows (including WSL2)

---

# 1. 项目愿景（Vision）

EmuLens 致力于构建一个面向 Android 模拟器的开源视觉识别与自动化基础设施。

通过整合 ADB、OCR、计算机视觉和统一 API，为开发者提供一套标准化的屏幕采集、文字识别、UI 元素定位和多设备管理能力。

EmuLens 不只是一个 OCR 工具，而是连接 Android 模拟器、视觉识别引擎与 AI Agent 的中间层。

## 1.1 核心愿景

建立统一的 Android Emulator Vision Platform，实现：

1. 多模拟器统一管理。
2. 自动化屏幕截图与图像采集。
3. 高精度 OCR 文字识别。
4. UI 元素定位与坐标提取。
5. 多设备并发识别与任务调度。
6. 统一 HTTP API 和 Python SDK。
7. MCP 接口，支持 AI Agent 调用。
8. 为游戏自动化、UI 自动化测试提供视觉能力。

## 1.2 项目定位

**EmuLens = Emulator Management + Screen Capture + OCR + Computer Vision + AI Automation Interface**

主要解决以下问题：

| 问题 | EmuLens 提供的能力 |
|---|---|
| 多台模拟器难以统一管理 | 统一设备管理器 |
| 截图需要编写重复 ADB 命令 | 标准化截图接口 |
| 游戏界面文字难以获取 | OCR 识别引擎 |
| 识别结果没有统一坐标格式 | 统一 UI 元素数据模型 |
| 多设备识别效率低 | 任务队列和并发调度 |
| Agent 难以直接使用 OCR | HTTP API、Python SDK、MCP |
| 不同 OCR 引擎切换困难 | 可插拔 OCR Provider |

---

# 2. 项目目标（Objectives）

## 2.1 第一阶段：基础 OCR 能力

建立稳定、可复用的本地 OCR 引擎。

目标：

- 使用 uv 管理 Python 环境和依赖。
- 集成 PaddleOCR 3.x。
- 支持中文、英文及数字识别。
- 支持本地图片识别。
- 支持 JSON 结果输出。
- 提取文字、置信度、坐标。
- 支持图片缩放和预处理。
- 支持模型缓存和配置管理。

验收标准：

- 能够稳定识别 PNG、JPG、JPEG 图片。
- 能够输出标准化 JSON。
- 能够保留每个文本区域的坐标。
- 能够输出识别置信度。
- 能够记录每次识别耗时。
- 模型初始化与单次推理耗时可以分别统计。

## 2.2 第二阶段：ADB 设备管理

建立统一的 Android 设备管理模块。

目标：

- 自动发现 ADB 设备。
- 支持 USB 和 TCP/IP 连接设备。
- 支持多设备管理。
- 获取设备型号、分辨率、Android 版本。
- 获取设备在线状态。
- 支持设备截图。
- 支持设备截图与 OCR 一体化执行。
- 处理设备断开、超时和重连。

验收标准：

- 支持同时管理至少 5 台设备。
- 能够准确区分不同 ADB Serial。
- 能够独立对每台设备截图。
- 单台设备故障不影响其他设备。
- 支持设备状态定期刷新。
- 所有 ADB 操作具备超时和错误处理。

## 2.3 第三阶段：多设备 OCR 调度

建立多模拟器并发识别服务。

目标：

- 多设备截图任务调度。
- OCR 任务队列。
- 任务优先级。
- 并发任务数量控制。
- 任务状态管理。
- 任务超时与失败重试。
- 结果缓存。
- 设备级任务统计。

重点设计：

采用 ADB 采集与 OCR 推理解耦的架构。

初期使用单 OCR 引擎和有界任务队列，避免多个 PaddleOCR 实例同时占用大量内存。

根据实际性能测试，再决定是否引入多进程 OCR Worker。

任务状态：`queued → running → success / failed / cancelled`。ADB 超时与设备离线默认重试 2 次（可配置）；OCR 推理失败重试 1 次；输入非法不重试。

验收标准：

- 支持至少 5 台设备提交识别任务（允许排队；并发上限由基准测试确定）。
- 不发生任务结果串设备。
- 单台设备任务失败不影响其他任务。
- 支持任务 ID 和状态查询。
- 支持并发数量配置。
- 支持统计平均耗时、P95 耗时、吞吐量和失败率。

## 2.4 第四阶段：UI 元素识别

从单纯的文字识别升级到可供自动化使用的 UI 元素识别。

目标：

- 文本内容提取。
- 文本区域坐标提取。
- 置信度计算。
- 文本区域排序。
- 文本区域合并。
- 文字模糊匹配。
- 关键词查找。
- 区域裁剪。
- 屏幕区域识别。
- OCR 结果与原始截图关联。

未来扩展：

- 图标识别。
- 按钮检测。
- 图片模板匹配。
- 图像相似度计算。
- 游戏 UI 元素检测。
- UI 状态识别。
- 屏幕场景分类。

验收标准：

- 能够通过关键词查找屏幕上的文字。
- 能够返回目标文字的中心坐标。
- 能够返回目标文字的边界框。
- 能够根据指定区域执行 OCR。
- 能够对识别结果进行置信度过滤。

## 2.5 第五阶段：统一 API 服务

建立标准化 OCR HTTP 服务。

目标：

- FastAPI 服务。
- 图片上传识别。
- ADB 截图识别。
- 多设备批量识别。
- OCR 任务提交。
- OCR 任务状态查询。
- 设备列表查询。
- 设备信息查询。
- 识别结果查询。
- 服务健康检查。

建议接口：

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | 服务健康状态 |
| GET | `/devices` | 获取设备列表 |
| GET | `/devices/{serial}` | 获取设备详情 |
| POST | `/devices/{serial}/capture` | 设备截图 |
| POST | `/ocr` | 上传图片 OCR |
| POST | `/ocr/capture` | 截图并识别 |
| POST | `/ocr/batch` | 多设备批量识别 |
| POST | `/tasks` | 提交异步任务 |
| GET | `/tasks/{task_id}` | 查询任务状态 |
| GET | `/results/{task_id}` | 获取识别结果 |

以上接口均已实现；请求/响应与错误码见 [docs/api.md](docs/api.md)。

验收标准：

- 所有接口具有统一响应结构。
- 支持错误码和错误信息。
- 支持请求超时控制。
- 支持任务 ID。
- 支持 OpenAPI 文档。
- 支持服务健康检查。
- 不同设备的任务结果相互隔离。

## 2.6 第六阶段：AI Agent 与 MCP 集成

让 EmuLens 成为 AI Agent 可以直接调用的视觉能力服务。

目标：

- 提供 MCP Server。
- 支持设备列表查询。
- 支持设备截图。
- 支持 OCR 识别。
- 支持关键词定位。
- 支持指定设备批量识别。
- 支持图像区域识别。
- 提供 Claude Code、Codex 等 Agent 的接入示例。

建议 MCP Tools：

| Tool | Description |
|---|---|
| `list_devices` | 获取设备列表 |
| `get_device_info` | 获取设备信息 |
| `capture_screen` | 获取设备截图 |
| `ocr_image` | 识别本地图片 |
| `ocr_device` | 截图并识别 |
| `ocr_batch` | 多设备批量识别 |
| `find_text` | 查找指定文字 |
| `find_text_coordinates` | 获取文字坐标 |
| `get_task_status` | 查询任务状态 |

当前已实现（M6）：`list_devices`、`get_device_info`、`capture_screen`、`ocr_image`、`ocr_device`、`ocr_batch`、`find_text`、`find_text_coordinates`、`get_task_status`。

验收标准：

- MCP Client 能够发现全部工具。
- 能够选择指定设备执行操作。
- 能够获得标准化 OCR 结果。
- 能够将识别坐标用于后续自动化操作。
- 支持任务执行失败和异常反馈。

---

# 3. 总体技术架构（Architecture）

EmuLens 采用模块化、分层式架构。组件图、时序图与依赖规则以 [docs/architecture.md](docs/architecture.md) 为准，本文不重复维护。

```text
AI Agent / HTTP Client → MCP / FastAPI → Task Scheduler（规划）
    → Device Manager（ADB）与 OCR Manager → OCR Provider → 标准结果
```

## 3.1 核心模块

| 模块 | 主要职责 |
|---|---|
| Device Manager | 设备发现、连接和状态管理 |
| ADB Controller | ADB 命令封装 |
| Screen Capture | 截图采集 |
| Image Processor | 图片处理与预处理 |
| OCR Manager | OCR 引擎生命周期管理 |
| OCR Provider | 不同 OCR 引擎适配 |
| Task Scheduler | 任务队列和调度 |
| Result Formatter | 统一结果结构 |
| API Server | HTTP API |
| MCP Server | AI Agent 接口 |

## 3.2 设计原则

1. 模块解耦：ADB、OCR、API 不相互依赖具体实现。
2. 引擎可替换：不将项目绑定到单一 OCR 引擎。
3. 设备隔离：任务和结果必须关联设备 Serial。
4. 资源可控：限制并发推理数量和内存使用。
5. 接口统一：内部模块与外部 API 使用统一数据模型。
6. 可观测：每个任务都可以追踪、统计和排错。
7. 易扩展：支持后续接入更多视觉模型。
8. 跨平台：尽量避免平台专属依赖。

---

# 4. 项目目录规划（Project Structure）

在现有项目结构基础上逐步演进。

```text
emulens/
├── .github/
│   ├── workflows/
│   │   ├── ci.yml
│   │   └── release.yml
│   ├── ISSUE_TEMPLATE/
│   └── PULL_REQUEST_TEMPLATE.md
│
├── docs/
│   ├── architecture.md
│   ├── diagrams/            # draw.io.svg 架构图（可编辑）
│   ├── superpowers/
│   │   ├── specs/           # 设计文档（验收后统一同步）
│   │   └── plans/           # 实施计划
│   ├── installation.md
│   ├── configuration.md
│   ├── api.md
│   ├── mcp.md
│   └── troubleshooting.md
│
├── models/
│   └── .gitkeep
│
├── output/                  # 运行时生成，已 gitignore
│
├── examples/
│   ├── single_device.py
│   ├── multi_device.py
│   ├── image_ocr.py
│   └── api_client.py
│
├── src/
│   └── emulens/
│       ├── __init__.py
│       ├── config.py
│       ├── sdk.py
│       │
│       ├── core/
│       │   ├── models.py
│       │   ├── exceptions.py
│       │   └── result.py
│       │
│       ├── device/
│       │   ├── emulator_manager.py
│       │   ├── adb_controller.py
│       │   └── adb_capture.py
│       │
│       ├── vision/
│       │   ├── image_processor.py
│       │   ├── text_locator.py
│       │   └── region_detector.py
│       │
│       ├── ocr/
│       │   ├── ocr_engine.py
│       │   ├── ocr_manager.py
│       │   └── providers/
│       │       ├── base.py
│       │       └── paddleocr_provider.py
│       │
│       ├── scheduler/
│       │   ├── task_queue.py
│       │   └── task_scheduler.py
│       │
│       ├── api/
│       │   ├── app.py
│       │   └── routes/
│       │       ├── devices.py
│       │       ├── ocr.py
│       │       └── tasks.py
│       │
│       └── mcp/
│           └── server.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── scripts/
│   ├── setup.sh
│   └── benchmark.py
│
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
├── README.md
├── ROADMAP.md
├── CONTRIBUTING.md
├── CHANGELOG.md
└── LICENSE
```

说明：

该目录是目标结构，不要求一次性全部实现。每个阶段只增加当前需要的模块，避免提前引入没有实际用途的复杂度。

---

# 5. 标准数据结构（Data Model）

统一 OCR 结果是整个项目最重要的基础之一。

建议内部采用统一 JSON Schema。

```json
{
  "schema_version": "1.0",
  "task_id": "task-001",
  "device": {
    "serial": "192.168.10.26:5557",
    "model": "2512BPNDAC"
  },
  "image": {
    "width": 1080,
    "height": 2400,
    "path": "output/captures/screenshot.png"
  },
  "ocr": {
    "engine": "paddleocr",
    "duration_ms": 125.6,
    "text_count": 3,
    "items": [
      {
        "text": "开始游戏",
        "confidence": 0.98,
        "bbox": [
          [400, 1000],
          [680, 1000],
          [680, 1080],
          [400, 1080]
        ],
        "center": [540, 1040]
      }
    ]
  },
  "status": "success",
  "created_at": "2026-12-11T10:00:00+08:00"
}
```

核心约定：

- 坐标以原始截图左上角为原点。
- X 轴向右，Y 轴向下。
- `bbox` 保留四边形坐标。
- `center` 表示区域中心点。
- `confidence` 范围为 0 到 1。
- 所有耗时统一使用毫秒。
- 设备信息与图片信息必须关联任务。
- `schema_version` 标识契约版本，字段不兼容变更时递增。
- `status` 取值：`success` / `error`；异步任务另有 `queued` / `running` / `failed` / `cancelled`。
- `confidence` 在 provider 不提供时为 `null`，不代表识别失败。
- 当前仅承诺单张图片识别；多页文档如需支持，再增加 `page_index`。
- 识别失败也应返回标准错误结构：

```json
{
  "schema_version": "1.0",
  "task_id": "task-001",
  "status": "error",
  "error": {"code": "OCR_FAILED", "message": "识别失败原因"},
  "created_at": "2026-12-11T10:00:00+08:00"
}
```

首批错误码：`INVALID_REQUEST`、`IMAGE_NOT_FOUND`、`INVALID_IMAGE`、`OCR_FAILED`、`DEVICE_OFFLINE`、`ADB_TIMEOUT`。

---

# 6. 性能与质量目标（Performance & Quality）

性能目标应通过真实硬件基准测试确定，不应在缺乏实测数据时承诺固定吞吐量。

## 6.1 性能指标

| 指标 | 初期目标 |
|---|---|
| 设备管理 | 至少 5 台在线设备 |
| 单图 OCR | 可稳定完成 |
| 批量识别 | 支持至少 5 台设备提交任务 |
| 任务隔离 | 不出现跨设备结果混淆 |
| 服务稳定性 | 支持持续运行测试 |
| 错误处理 | ADB 超时、断连、OCR 失败均可恢复 |
| 资源管理 | 可配置队列长度和推理并发量 |

## 6.2 性能测试指标

必须记录：

- OCR 模型初始化耗时。
- 单张图片推理耗时。
- ADB 截图耗时。
- 图片预处理耗时。
- API 请求耗时。
- 平均任务耗时。
- P50 / P95 / P99 延迟。
- 每分钟完成任务数。
- 任务失败率。
- CPU 使用率。
- 内存占用。

## 6.3 质量目标

- 单元测试覆盖核心模块。
- 关键接口具有集成测试。
- 每次提交自动运行 CI。
- 关键异常必须有明确错误信息。
- 不允许将模型缓存、截图、日志和个人配置提交到 Git。
- 发布版本必须附带变更记录。

## 6.4 已测基线（2026-12-11）

参考环境：macOS Apple Silicon，CPU 推理，PP-OCRv6_medium 模型。

- 模型初始化（缓存命中）：约 1.2s，单独计入 `init_duration_ms`。
- 单图 1536×1024：约 11.4s（不含初始化）。
- 5 台设备批量截图+识别（单 worker，720×1280）：总计约 32.8s，平均 6.56s，P95 7.55s，失败率 0（`scripts/benchmark.py`）。
- 据此，5 台设备串行识别约 57s。M3 必须先做基准测试，再决定 worker 数量与并发上限，不以固定吞吐量作为对外承诺。

---

# 7. 开发阶段与里程碑（Milestones）

建议采用六个主要版本逐步推进。

## Milestone 0 — Project Bootstrap

**目标：完成开源项目初始化。**

工作内容：

- 确定 EmuLens 项目名称。
- 创建 GitHub 仓库。
- 整理现有 PaddleOCR 代码。
- 迁移为标准 Python Package。
- 完善 pyproject.toml。
- 配置 uv.lock。
- 增加 README。
- 增加 MIT License。
- 增加 .gitignore。
- 建立基础测试结构。
- 配置 GitHub Actions CI（ruff + 单元测试）。
- 增加 CONTRIBUTING / SECURITY / CHANGELOG / CODE_OF_CONDUCT。
- 英文 README 与 README.zh-CN.md。

交付：

- 可安装的 Python 项目。
- 完整依赖管理。
- 本地 OCR 测试通过。
- GitHub 仓库可运行。

## Milestone 1 — OCR Core v0.1.0

**目标：建立稳定的 OCR 核心能力。**

工作内容：

- OCR Engine。
- PaddleOCR Provider。
- 图片读取和预处理。
- 识别结果标准化。
- JSON 导出。
- OCR 性能统计。
- 模型缓存配置。
- Provider 选择配置（默认 `paddleocr`，通过环境变量或配置对象）。
- 图片预处理配置（降采样阈值可配置）。
- 单元测试。

交付：

- 图片 OCR。
- 中文和英文识别。
- 标准化文本坐标。
- 识别耗时统计。

## Milestone 2 — ADB Integration v0.2.0

**目标：实现 Android 模拟器统一接入。**

工作内容：

- ADB 设备发现。
- 设备状态管理。
- 设备信息读取。
- 单设备截图。
- 多设备截图（串行）。
- 断连检测。
- 超时和异常处理。

交付：

- 支持多设备。
- 设备截图命令。
- 设备列表接口。
- 截图文件自动管理。

## Milestone 3 — Multi-Device OCR v0.3.0

**目标：支持多模拟器并行 OCR。**

工作内容：

- OCR Task Queue。
- Task Scheduler。
- 多设备批量截图与识别（调度）。
- 任务状态管理。
- 失败重试。
- 结果缓存（按基准测试结果决定是否引入）。
- 性能基准测试，并据此确定 worker 数量与并发上限。

交付：

- 多设备 OCR。
- 任务 ID。
- 任务状态查询。
- 设备级任务统计。
- 并发控制。

## Milestone 4 — Vision API v0.4.0

**目标：提供统一 HTTP 服务。**

工作内容：

- FastAPI 服务。
- 图片上传 OCR。
- 设备截图 OCR。
- 批量 OCR。
- 异步任务接口。
- 任务结果查询。
- API 错误处理。
- OpenAPI 文档。
- API 使用示例（`examples/api_client.py`）。

交付：

- 可独立运行的 OCR Server。
- 完整 HTTP API。
- API 使用示例。
- 服务部署文档。

## Milestone 5 — UI Vision v0.5.0

**目标：从 OCR 升级到 UI 元素识别。**

工作内容：

- 关键词定位。
- 文本坐标查询。
- 区域 OCR。
- 文本匹配。
- 图片模板匹配。
- UI 元素数据模型。
- 坐标转换。
- 视觉识别扩展接口。

交付：

- 文字定位。
- UI 区域识别。
- 结构化 UI 识别结果。

## Milestone 6 — Agent & MCP v1.0.0

**目标：成为 AI Agent 可直接调用的视觉基础设施。**

工作内容：

- MCP Server。
- MCP Tools。
- Python SDK。
- Agent 接入示例。
- 多设备任务调度完善。
- 安全控制。
- 性能优化。
- 完整文档。
- 自动化测试。
- 稳定性测试。
- 可选：Linux/Windows 兼容性验证。

交付：

- EmuLens v1.0.0。
- MCP 集成。
- HTTP API。
- Python SDK。
- 完整使用文档。
- 可复现的测试报告。

---

# 8. 技术选型（Technology Stack）

| 领域 | 技术 | 用途 |
|---|---|---|
| 编程语言 | Python 3.12+ | 核心开发 |
| 包管理 | uv | 环境和依赖管理 |
| OCR | PaddleOCR 3.x | 文字识别 |
| 深度学习框架 | PaddlePaddle | OCR 推理 |
| 设备控制 | ADB | Android 设备控制 |
| 图像处理 | OpenCV | 图像处理 |
| API | FastAPI | HTTP 服务 |
| ASGI Server | Uvicorn | API 运行 |
| 数据校验 | Pydantic | 数据模型 |
| 测试 | pytest | 自动化测试 |
| 日志 | Python logging | 运行日志 |
| 代码检查 | Ruff | 格式和静态检查 |
| MCP | Python MCP SDK | Agent 接入 |
| CI/CD | GitHub Actions | 自动测试和发布 |

设计原则：

- 核心 OCR 功能不依赖 API Server。
- ADB 模块不依赖 PaddleOCR。
- MCP 通过公开 API 或核心服务接口调用能力。
- 尽可能保持轻量化。
- 根据真实性能测试决定是否增加 Redis、数据库或分布式任务队列。

---

# 9. GitHub 开源规划（Open Source Strategy）

## 9.1 仓库基础信息

Repository:

`emulens`

Description:

`An open-source OCR and computer vision toolkit for Android emulators, powered by ADB and PaddleOCR.`

Topics:

`android`, `emulator`, `adb`, `ocr`, `paddleocr`, `computer-vision`, `python`, `uv`, `fastapi`, `game-automation`, `ui-automation`, `android-automation`, `mcp`

License:

MIT

## 9.2 README 内容

README 应包含：

1. 项目介绍。
2. 核心功能。
3. 系统架构。
4. 功能路线图。
5. 环境要求。
6. 安装步骤。
7. OCR 快速开始。
8. ADB 设备接入。
9. 多设备识别。
10. HTTP API 使用。
11. MCP 接入。
12. 配置说明。
13. 性能测试。
14. 常见问题。
15. 贡献指南。

建议提供英文主 README，并提供中文文档 `README.zh-CN.md`。

## 9.3 开源质量要求

- 使用 MIT License。
- 提供 CONTRIBUTING.md。
- 提供 CODE_OF_CONDUCT.md。
- 提供 SECURITY.md。
- 提供 CHANGELOG.md。
- 使用 GitHub Issues 管理问题。
- 使用 GitHub Releases 管理版本。

## 9.4 版本规范

遵循 Semantic Versioning：

- `0.x.0`：开发阶段。
- `1.0.0`：首个稳定版本。
- `1.x.0`：新增功能。
- `1.0.x`：问题修复。

---

# 10. 项目安全与合规（Security）

EmuLens 是本地自动化开发工具，应明确以下安全边界：

1. 默认仅监听本机地址。
2. 远程访问需要明确配置。
3. 不默认暴露 ADB TCP 端口到公网。
4. API 支持访问认证扩展。
5. 不在日志中记录敏感数据。
6. 不将用户截图自动上传到第三方服务。
7. 不将模型文件和测试截图默认提交到 Git。
8. 明确第三方 OCR 模型和依赖的许可证。
9. ADB 操作必须限定在用户授权的设备范围内。
10. 上传图片设置大小上限（默认 20MB，可配置），超限直接拒绝。
11. ADB serial 需格式校验（字母、数字及 `.`、`_`、`:`、`-`），截图仅写入 `output/`。
12. 截图与临时文件按保留策略清理，避免长期堆积。

---

# 11. 第一阶段具体执行计划（Execution Plan）

建议不要一开始就实现所有功能，优先把当前已有代码整理成可发布的开源项目。

> 状态更新于 2026-12-11；已完成项不在后续里程碑重复验收。

## 第一批任务：项目初始化

- [x] 将项目正式命名为 EmuLens。
- [x] 创建 GitHub 仓库。
- [x] 迁移现有代码到标准包结构。
- [x] 配置 pyproject.toml。
- [x] 使用 uv.lock 固定依赖。
- [x] 完善 README。
- [x] 增加 MIT License。
- [x] 完善 .gitignore。
- [x] 建立 pytest 测试结构。
- [x] 完成首次 GitHub Push。
- [x] 配置 GitHub Actions CI。
- [x] 增加 CONTRIBUTING / SECURITY / CHANGELOG / CODE_OF_CONDUCT。
- [x] 英文 README 与 README.zh-CN.md。

## 第二批任务：OCR Core

- [x] 重构 OCR Engine。
- [x] 统一 OCR 结果结构。
- [x] 增加坐标转换。
- [x] 增加置信度过滤。
- [x] 增加 OCR 耗时统计。
- [x] 增加图片预处理配置（降采样阈值可配置）。
- [x] 增加 Provider 选择配置。
- [x] 增加异常处理。
- [x] 增加单元测试。

## 第三批任务：ADB Integration

- [x] 重构 Emulator Manager。
- [x] 实现设备自动发现。
- [x] 实现设备状态查询。
- [x] 实现设备信息读取。
- [x] 实现设备截图。
- [x] 实现多设备批量截图。
- [x] 增加设备断连处理。
- [ ] 增加截图任务日志。

## 第四批任务：Multi-Device OCR

- [x] 增加任务队列。
- [x] 增加并发控制。
- [x] 增加批量 OCR。
- [x] 增加任务状态管理。
- [ ] 增加结果缓存（按基准测试决定，当前未引入）。
- [x] 完成五台设备并发测试。
- [x] 输出性能基准报告。

## 第五批任务：API 与 MCP

- [x] 建立 FastAPI 服务。
- [x] 实现设备接口。
- [x] 实现 OCR 接口。
- [x] 实现批量识别接口。
- [x] 实现异步任务接口。
- [x] 建立 MCP Server。
- [x] 增加 Agent 接入示例。

---

# 12. 首个公开版本的范围（Initial Public Release）

建议首个公开版本定为：

**EmuLens v0.1.0 — OCR Core**

首发承诺以下能力：

- 本地图片 OCR。
- PaddleOCR 引擎封装。
- OCR 标准 JSON 输出（含 `schema_version`）。
- 基础 OCR 性能统计。
- uv 安装与运行。
- 英文 README 与 README.zh-CN.md。

不计入 v0.1.0 验收：

- ADB 能力：代码已存在，v0.2.0（Milestone 2）正式验收。
- MCP 与 HTTP API：当前为 preview，正式纳入 Milestone 4/6。
- 复杂任务调度、图标检测和分布式服务。

这样能够保证项目尽早开源，同时避免首发版本过度复杂。

---

# 13. 项目成功标准（Success Criteria）

EmuLens 的成功不以功能数量作为唯一标准，而以实际可用性和可扩展性衡量。

长期目标：

1. 成为稳定的 Android 模拟器 OCR 开源工具。
2. 支持多台模拟器统一管理。
3. 提供标准化 UI 文字和坐标识别。
4. 为游戏自动化测试提供基础视觉能力。
5. 能够被 Claude Code、Codex 等 AI Agent 调用。
6. 提供可复用的 API、SDK 和 MCP 接口。
7. 支持 macOS、Linux、Windows。
8. 建立活跃、可持续的开源项目社区。

**最终愿景：**

EmuLens should become a reusable visual intelligence layer for Android automation — connecting emulators, computer vision, and AI agents through one unified interface.

---

# 14. 项目开发原则（Development Principles）

- 先完成可运行版本，再增加抽象层。
- 先保证单设备稳定，再扩展多设备并发。
- 先验证性能，再决定多进程和分布式方案。
- 统一数据结构，避免模块之间重复定义。
- OCR 引擎可替换，不把业务逻辑绑定到 PaddleOCR。
- 所有关键模块必须具备测试。
- 所有公开接口必须有文档。
- 每个版本都必须有明确验收标准。
- 不为了技术复杂度而引入不必要的依赖。

**EmuLens 的核心价值不是重新实现 OCR，而是把 OCR、ADB 和视觉自动化能力组合成一套开发者可以直接使用、扩展和集成的基础设施。**