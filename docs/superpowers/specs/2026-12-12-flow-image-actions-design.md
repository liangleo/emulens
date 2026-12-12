# 流程图片动作设计（wait_image / tap_image）

日期:2026-12-12
状态:待确认

## 目标

让 YAML 流程能按画面内容操作无文字图标:等待图标出现、点击图标。现在图标类 UI 只能写死坐标 `tap`，换分辨率或布局就失效；文字动作管“写了什么”，图片动作补上“长什么样”。

## 非目标

- `assert_image` / `wait_gone` 的图片版本（等有需求再加）
- `region` 限定搜索区域（全屏匹配只有几十毫秒，先不加）
- 图片动作上的 `when_text` / `while_text` 条件
- 多尺度、旋转不变匹配
- 与屏幕缓存（`screens`/dHash）联动:那套是整屏命中缓存 OCR，不能定位图标
- 流程 DSL 之外的新 MCP 工具（`find_image`/`tap_image` 已存在）

## 方案与取舍

**A. 在 runner 里加两个动作，复用 `vision.template.match_template` 和现有轮询模式（选定）**
与 `wait_text`/`tap_text` 一一对应，agent 已有心智模型；`tap_text` 本身就是“轮询到出现再点”，`tap_image` 保持一致。算法已在 MCP 工具里验证过。

**B. 给 `tap_text` 增加 `template` 参数**
一个动作两种语义，参数组合爆炸（keyword/template 二选一），报错和文档都会变绕。弃用。

**C. 扩展屏幕缓存做图标定位**
缓存用的是整屏 dHash，回答“是不是同一屏”，不能回答“图标在哪”。弃用。

## 接口

两个动作共享参数:

| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `template` | 是 | — | PNG 路径；相对路径按**流程文件所在目录**解析，允许绝对路径 |
| `threshold` | 否 | `0.8` | 0–1 相似度阈值，非法值报中文错误 |
| `timeout` | 否 | 流程 `defaults.timeout`（默认 15s） | 轮询超时 |
| `interval` | 否 | 流程 `defaults.interval`（默认 1s） | 轮询间隔 |

### `wait_image`

轮询截图+匹配，直到命中；超时报错。成功 detail:

```json
{"template": "/abs/flows/p/templates/close.png", "confidence": 0.99,
 "bbox": [630, 92, 72, 68], "center": [666, 126],
 "screenshot": "/abs/output/.<serial>-latest.png"}
```

失败:`FlowError("等待图片超时：<template>")`。

### `tap_image`

同样轮询到命中，然后点击 `center`；detail 在上面基础上加 `x`、`y`。失败:`FlowError("等待图片超时：<template>")`（与 `tap_text` 的“等待超时”语义一致）。

### 示例

```yaml
name: 关闭月卡弹窗
serial: 192.168.10.26:5557
steps:
  - action: wait_image
    template: templates/close-x.png
    timeout: 5
  - action: tap_image
    template: templates/close-x.png
```

模板放在流程同目录的 `templates/` 下，与 MCP `crop_screenshot` 的输出约定一致。

## 实现要点

- `ACTIONS` 增加 `wait_image`、`tap_image`；`_HANDLERS` 注册两个处理函数
- 新增 `_poll_image(step, ctx, *, tap_it: bool)`:
  - 解析模板路径（`base_dir / template`，`expanduser().resolve()`），不存在 → `FlowError("模板不存在：<path>")`
  - `validate_threshold` 先于首次截图
  - 循环:`_latest_capture(ctx)` 截图 → `match_template(image, template, threshold)` → 命中则返回；超时抛 `FlowError`
  - 每次截图覆盖 `output/.<serial>-latest.png`（与 `_ocr_items` 相同），不额外堆文件
- 抽取 `_latest_capture(ctx)` helper，`_ocr_items` 改用它，避免两处重复路径
- 不做坐标缩放:匹配坐标就是当前截图实际像素（`_scale_point` 只服务固定坐标动作）
- `flow_guide`、`docs/flows.md` 增加两个动作、参数与示例；`AGENTS.md` 动作说明顺带同步

## 测试

- runner 单测（mock `capture_screenshot` 返回真实合成图）:
  - `wait_image` 命中，detail 的 bbox/center/confidence 正确
  - `tap_image` 命中后点击 center（mock `tap`）
  - 超时:图片不存在于画面，`timeout=0.1`、`interval=0.01` → `等待图片超时`
  - 模板不存在、阈值非法 → 中文 `FlowError`
  - 模板相对路径按流程文件目录解析
  - `optional: true` 时超时被标记为 skipped（走现有通用逻辑，加一条确认）
- `flow_guide` 覆盖全部动作的既有测试会自动覆盖新动作
- 真机验收:用 `flows/starwars/templates/close-x.png` 写一条两步骤流程，在月卡弹窗上跑通，报告 detail 含实际坐标与 confidence；再删掉模板文件名验证“模板不存在”报错

## 风险

- 模板与分辨率绑定，沿用 `docs/mcp.md` 的说明；流程里的 `resolution` 不影响图片动作（不缩放）
- 轮询间隔默认 1s，最短可能多等一次 interval；需要更灵敏时在步骤上显式写 `interval`
- 模板被替换后无需刷新任何缓存，每次轮询都重新读图