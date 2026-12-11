# 声明式 YAML 流程引擎设计（第 4 层）

## 目标

让每个游戏/测试项目用自己的 YAML 描述操作流程，EmuLens 提供通用 runner：截图、OCR、等待、点击、滑动、输入，产出可复盘的步骤报告。首个落地场景为 `starwars/server` 的 rtplab 真机四段采集（231 房、枪 2000、四段打法）。

## 分层

- 机制（EmuLens）：YAML 解析、步骤执行、等待轮询、变量替换、失败报告。
- 策略（项目仓库）：`flows/*.yaml`，描述本项目界面与操作序列；EmuLens 不含任何游戏逻辑。

## 文件格式

```yaml
name: starwars-231-capture        # 必填
description: 231 真机四段采集     # 可选
serial: "{serial}"                # 可选，默认取 CLI --serial
resolution: [720, 1280]           # 可选，坐标基准，默认 720x1280；tap/swipe 自动按设备分辨率缩放
defaults:                         # 可选，步骤默认值
  timeout: 15
  interval: 1.0
steps:
  - action: wait_text
    keyword: 休闲战场
    timeout: 30
  - action: tap_text
    keyword: 新手场
  - action: swipe
    from: [600, 900]
    to: [200, 700]
    duration_ms: 300
  - action: type_text
    text: "10001234"
  - action: tap
    x: 360
    y: 640
  - action: keyevent
    key: back
  - action: screenshot
    path: output/flows/seg1-start.png
  - action: sleep
    seconds: 180
  - action: assert_text
    keyword: 获得5万赢金
    timeout: 60
```

## 动作集（v1）

| action | 参数 | 行为 |
|---|---|---|
| `wait_text` | `keyword, mode?, ignore_case?, min_confidence?, region?, timeout?, interval?` | 轮询 OCR 直到出现，超时失败 |
| `wait_gone` | 同 `wait_text` | 轮询直到消失 |
| `assert_text` | 同 `wait_text` | 同等待，失败信息标记为断言 |
| `tap_text` | `keyword, mode?, ignore_case?, min_confidence?, timeout?, interval?` | 等待出现后点击第一个匹配中心 |
| `tap` | `x, y` | 坐标点击 |
| `swipe` | `from: [x,y], to: [x,y], duration_ms?` | 滑动 |
| `type_text` | `text` | `adb shell input text`，仅 ASCII |
| `keyevent` | `key`（back/home/enter 等 Android key 名或数字） | 按键 |
| `screenshot` | `path?` | 截图，默认 `output/flows/<name>-<n>.png` |
| `sleep` | `seconds` | 等待 |
| `launch_app` | `package` | 启动应用 |
| `clear_text` | `count?` | 清空输入框 |
| `flow` | `path, variables?` | 执行子流程；相对路径按父流程目录解析，继承变量，检测循环引用 |
| `repeat` | `times, steps, interval?` | 重复执行一组步骤 |

- 变量：内置 `{serial}`，`--var k=v` 可覆盖任意 `{k}`；仅替换字符串参数。
- 设备动作前统一走 OCR 轮询（`wait_text`/`tap_text`），避免固定 sleep；`sleep` 仅用于明确的时长段。
- 失败：fail-fast；失败步骤自动截图 `output/flows/<name>-fail-<n>.png`；报告写 `output/flows/<name>-<timestamp>.json`，含每步耗时与错误；退出码非 0。
- 不支持：循环/条件分支、HTTP/Shell 步骤、断言库。外部准备与校验仍由项目脚本/Makefile 完成，避免 runner 变成通用执行器。

## 实现

- `src/emulens/flows/runner.py`：加载（PyYAML，转为直接依赖）、校验、变量替换、执行、报告。
- `src/emulens/flows/cli.py`：console script `emulens-flow`（`run <file> --serial ... --var k=v --output-dir ...`）。
- `src/emulens/adb_input.py`：新增 `swipe`、`type_text`、`keyevent`。
- `src/emulens/sdk.py`：`EmuLens.run_flow(path, serial=..., variables=...)`。
- `src/emulens/mcp_server.py`：新增 `run_flow` 工具（项目方通过 MCP 直接执行整段流程）。
- `examples/flows/demo.yaml`：按 [真机四段采集操作链路](../../../../gitlab/games/starwars/server/docs/rtplab/参考资料/真机四段采集操作链路.md) 编写骨架，含注释；实际运行前由项目方填账号与界面文案。

## 验收

- 单测：YAML 解析/校验、变量替换、动作分发、等待超时、失败报告与截图。
- 文档：`docs/flows.md`，含格式说明、动作表、starwars 示例说明。
- 真实设备：对已连接设备执行导航类流程（如 `wait_text` + `tap_text` 底部页签），验证报告产物；不执行收费/战斗操作。