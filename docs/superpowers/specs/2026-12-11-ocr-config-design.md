# EmuLens OCR 配置化（M1 收尾）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

补完 ROADMAP M1 的两个配置项：OCR Provider 可选择、图片降采样阈值可配置。当前 Provider 固定为 PaddleOCR，1920px 阈值写死在引擎里。

## 目标

- 环境变量 `EMULENS_OCR_PROVIDER` 选择 Provider（当前支持 `paddleocr`，未知值报错）。
- 环境变量 `EMULENS_MAX_IMAGE_SIZE` 配置降采样上限（默认 1920，`0` 表示关闭）。
- 引擎构造时可显式覆盖配置，便于测试与嵌入。
- 非法配置给出中文 `ValueError`。

## 非目标

- 新增第二种 OCR 引擎实现（RapidOCR 等仍为未来扩展）。
- 配置文件（YAML/TOML）；本阶段只支持环境变量 + 构造参数。

## 约束

- 不新增依赖。
- 默认行为不变：不设环境变量时仍是 PaddleOCR + 1920px。
- 区域 OCR 与整图 OCR 使用同一阈值。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. `config.Settings` + Provider 注册表 | 环境变量解析集中、可注入引擎 | **选用** |
| B. 只在引擎里读 `os.getenv` | 改动最少 | 拒绝：散落、难测 |
| C. TOML 配置文件 | 更灵活 | 拒绝：当前无需求，YAGNI |

## 已定决策

- `Settings(ocr_provider: str, max_image_size: int)`；`load_settings(env=None)` 读取环境变量。
- `create_provider(name)` 通过注册表创建；未知名称列出可用项。
- `OCREngine(provider=None, max_image_size=None)`：`None` 时使用环境配置；显式传值优先。
- `max_image_size=0` 跳过降采样。
- 环境变量名：`EMULENS_OCR_PROVIDER`、`EMULENS_MAX_IMAGE_SIZE`。

## 接口

```python
Settings(ocr_provider="paddleocr", max_image_size=1920)
load_settings(env: Mapping[str, str] | None = None) -> Settings
create_provider(name: str) -> OCRProvider
OCREngine(provider: OCRProvider | None = None, max_image_size: int | None = None)
```

## 留给实现者

- 配置文件、Provider 专属参数（如语言/设备）在需要时再扩展。