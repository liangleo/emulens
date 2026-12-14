# 声明式 YAML 流程

EmuLens 提供通用流程 runner：用 YAML 描述「等待、断言、点击、滑动、输入」，由各游戏/测试项目维护自己的流程文件。EmuLens 不含任何游戏逻辑。

- 流程库目录：默认 `flows/`，可用 `EMULENS_FLOWS_DIR` 覆盖；`flows/` 是本地运行库（内容不提交 Git，仅保留目录），模板放在 `examples/flows/`
- 变量：内置 `{serial}`，其余通过 `--var KEY=VALUE` 传入
- 报告：`<EMULENS_OUTPUT_DIR>/flows/<name>-<timestamp>.json`（默认 `output/flows/`）；失败时自动截图到同目录

## 文件格式

```yaml
name: my-game-smoke            # 必填
description: 冒烟流程           # 可选
serial: "{serial}"             # 可选，默认取 --serial
resolution: [720, 1280]        # 可选，坐标基准，默认 720x1280
defaults:                      # 可选，步骤默认值
  timeout: 15
  interval: 1.0
steps:
  - action: wait_text
    keyword: 开始游戏
    timeout: 30
  - action: tap_text
    keyword: 开始游戏
  - action: type_text
    text: "{account}"
```

## 动作

| action | 参数 | 说明 |
|---|---|---|
| `wait_text` | `keyword, mode?, ignore_case?, min_confidence?, region?, timeout?, interval?` | 轮询 OCR 直到出现 |
| `wait_gone` | 同上 | 轮询直到消失 |
| `assert_text` | 同上 | 同等待；失败信息标记为断言 |
| `tap_text` | 同上 | 等到出现后点击第一个匹配中心 |
| `tap` | `x, y` | 坐标点击（设备像素） |
| `tap_any` | `conditions: [{when_text, x, y, region?, mode?, ignore_case?, min_confidence?}]` | 截图 1 次、OCR 1 次，按顺序匹配条件并点击第一个命中项；都不中该步 skipped |
| `swipe` | `from: [x,y], to: [x,y], duration_ms?` | 滑动 |
| `type_text` | `text` | 输入文本：ASCII 走 `input text`（空格转 `%s`），非 ASCII 走 ADBKeyboard 广播 |
| `keyevent` | `key` | `back` / `home` / `enter` / `menu` / `tab` 或数字键值 |
| `screenshot` | `path?` | 截图，默认 `output/flows/<name>-<n>.png` |
| `sleep` | `seconds` | 固定等待，仅用于明确的时长段 |
| `launch_app` | `package` | 通过 Launcher 启动应用（如 `cn.xkfk.games.starwars`） |
| `clear_text` | `count?` | 光标移到末尾并退格 `count` 次（默认 32） |
| `flow` | `path, variables?` | 执行子流程（相对路径按当前流程文件所在目录解析） |
| `repeat` | `times, steps, interval?, while_text?, while_gone_text?` | 重复执行一组步骤 `times` 次，每次间隔 `interval` 秒；`while_text` 存在 / `while_gone_text` 不存在时才执行该轮 |
| `wait_image` | `template, threshold?, timeout?, interval?` | 轮询截图做模板匹配，直到图标出现；`template` 相对流程文件目录解析 |
| `tap_image` | 同上 | 等到出现后点击匹配中心 |

`mode` 与 `/vision/find` 一致：`contains`（默认）、`exact`、`fuzzy`（相似度 ≥ 0.6）。`region` 为 `[x, y, w, h]`，坐标相对原图。

### 分辨率适配

- 流程中的 `tap` / `swipe` 坐标按 `resolution`（默认 `720x1280`）编写；运行时读取设备实际分辨率（`wm size`，优先 Override size）并按比例缩放。
- `tap_text` 使用 OCR 返回的设备像素坐标，不做缩放；`tap_any` 的 `x`/`y` 与 `tap` 一样按 `resolution` 缩放。
- 流程默认按竖屏编写；横屏设备需要用横屏坐标重新编写或调整 `resolution`。

### 图标模板

无文字图标（关闭按钮、宝箱、功能入口）用 `wait_image` / `tap_image` 按画面定位，不要写死坐标。

- 模板放流程同目录 `templates/` 下，PNG；与设备截图分辨率绑定，不随 `resolution` 缩放。
- 裁剪：MCP `crop_screenshot(截图路径, [x, y, w, h], "<项目>", "<名称>")` 从 `output/` 或 `flows/` 的整屏截图裁出。
- `template` 相对当前流程文件目录解析，也可写绝对路径；`threshold` 默认 `0.8`，`timeout` / `interval` 默认继承流程 `defaults`。
- 图标加 `optional: true` 时，超时只把该步标记为 skipped。

```yaml
steps:
  - action: wait_image
    template: templates/close-x.png
    timeout: 5
  - action: tap_image
    template: templates/close-x.png
```

## 界面缓存

游戏界面高度相似时，可以让流程复用参考截图的 OCR 结果，跳过每轮实时 OCR。

目录：

```text
flows/starwars/
  screens/
    main.png          # 参考截图，每个界面一张
    main.json         # 首次命中时自动生成，缓存该图的 OCR 结果
  task-panel-smoke.yaml
```

流程顶部可选配置（缺省关闭）：

```yaml
screens:
  dir: screens          # 相对当前流程文件；目录不存在则不启用
  match_distance: 20    # 整屏 dHash 阈值（64 位，越小越严）
  band_distance: 12     # 底部区域 dHash 阈值
```

规则：

- 整屏 dHash（裁掉顶部 4% 状态栏）、底部 45% dHash，加上 64×64 灰度像素差共同判定；弹窗覆盖主界面会 miss，避免复用主界面的旧文本。
- 只匹配与当前截图同尺寸的参考图；其它分辨率忽略。
- 首次命中参考图时才 OCR 它，并把结果写入同名 `.json`；之后直接复用。
- 命中后如果步骤带 `region`，只保留中心落在区域内的条目。
- 未命中回落实时 OCR；参考图损坏或侧车失效会自动重算。
- `tap.when_text`、`tap_any` 与 `repeat.while_text`/`repeat.while_gone_text` 始终实时 OCR，避免用缓存判断弹窗等状态。
- 单个步骤可用 `cache: false` 强制实时 OCR。
- 报告步骤里出现 `cache_hit: "<界面名>"`，流程报告顶层有 `screen_cache: {hits, misses, references}`。
- 排查命中率时把 `emulens.flows` logger 开到 DEBUG；miss 会记录最近参考图的名称、双哈希距离与像素差。

### 何时加参考图

参考图有冷启动成本：首次命中要对整张参考图做 OCR（本机约 +5s），之后每次命中才省约 0.5–2s，所以至少要跨步骤或跨运行命中 2–3 次才回本。

满足以下条件再加：

- 同一画面在流程中被多个步骤等待/点击，或单步长时间轮询；
- 识别的是全屏或大区域（已缩到小 `region` 的单次识别收益很小）；
- 画面稳定：操作完成后的静止态，不是动画过渡帧；
- 同一画面被多个流程复用（回本更快）。

不要加：只出现一次的界面、转场动画、内容随机的弹窗、底部区域高频变化的滚动列表。

验收：连跑两次（第一次冷、第二次热），热跑报告 `screen_cache.hits > 0` 且 `misses` 低、总耗时低于基线；miss 多时把 `emulens.flows` 开到 DEBUG 看最近距离再调 `match_distance`/`band_distance`；出现误命中时改用专属目录或对该步 `cache: false`。

参考图来源：从 `output/flows/` 的结束/失败截图或手动截图复制到 `screens/`，每个界面一张；界面改版后替换 PNG 即可。经用户确认后，agent 也可以用 MCP `capture_screen(serial, path="<项目>/screens/<界面>.png")` 直接写入 `flows/` 内（只允许 `.png`）。

## 给非开发同学的建议

- 只用 `wait_text` / `tap_text` 推进流程，不要用固定 `sleep` 猜界面。
- 文案位置固定时，给 `wait_text` / `assert_text` / `wait_gone` 加 `region` 只识别相关区域；实测单步 OCR 可从 6–7 秒降到 1–3 秒，同时减少误匹配。只有需要全屏任意位置找文本时才省略 `region`。
- 文案以客户端实际显示为准；OCR 会把多行文本拆成多条，优先用短关键词匹配（`contains`）。
- 按钮位置不固定时使用 `tap_text`，不要写死坐标。
- 修改后先运行一次短流程验证；失败报告里能看到失败步骤、耗时和现场截图。
- 流程文件放在 `flows/<项目>/` 下便于管理。

## CLI

```bash
uv run emulens-flow flows/example/example-suite.yaml --serial <serial> --var name=demo
```

退出码：成功 `0`，流程失败 `1`。报告路径会打印在最后一行。

路径基准：CLI 按文件系统解析（相对当前工作目录），不受 `EMULENS_FLOWS_DIR` 影响；SDK `EmuLens.run_flow(path)` 与 CLI 相同；MCP `run_flow` 的 `path` 以流程库（`EMULENS_FLOWS_DIR`）为基准，且不能指向库外。

反复跑流程时，每个 `emulens-flow` 进程都会重新加载一份 PaddleOCR。可以先启动 `uv run emulens-server`，再用 `EMULENS_OCR_PROVIDER=remote` 运行流程，复用服务进程里的同一份模型（详见 [configuration.md](configuration.md#共享模型remote-provider)）。

## MCP

| Tool | 参数 | 说明 |
|---|---|---|
| `list_flows` | — | 列出流程库中的 YAML |
| `read_flow` | `path` | 读取流程原文 |
| `write_flow` | `path, content` | 创建/覆盖，写入前校验语法与动作 |
| `flow_guide` | — | 返回本文的精简速查；只有 MCP 连接、读不到仓库文档时先调用 |
| `promote_screen_reference` | `source, project, name` | 把 `output/` 中的候选截图复制为 `flows/<project>/screens/<name>.png` |
| `run_flow` | `path, serial, variables?` | 执行流程，返回步骤报告；`path` 相对 `flows/` 解析 |
| `submit_flow` | `path, serial, variables?` | 后台执行并立即返回 `task_id`；用 `get_task_status` 轮询报告，避免长流程触发客户端调用超时 |

Agent 可以据此「新建流程 → 校验 → 执行」；`write_flow` 只允许写入 `flows/` 目录（防误写其他文件）。注意 MCP 的 `path` 基准与其他入口不同：相对流程库解析、限制在库内；CLI/SDK 仍按 cwd 解析。无源码环境下 agent 读不到本文件，编写流程前应先调 `flow_guide`（MCP 启动的 `instructions` 里也会提示）。

长时间流程（可能超过客户端 MCP 调用超时，部分客户端约 30 分钟）用 `submit_flow` 提交后台执行，它会立即返回 `task_id`；再用 `get_task_status(task_id)` 轮询，成功时 `result` 就是与 `run_flow` 相同的报告。它与 OCR 任务共用调度器队列（默认单 worker，`EMULENS_WORKERS` 可调）；同一设备的任务会排队。

## 组合测试套件

流程可以拆分为可复用模块，再用 `flow` 步骤叠加执行（共享 serial 与变量，子流程报告单独落盘）：

```yaml
# flows/<项目>/capture-suite.yaml（示意）
name: my-game-capture-suite
steps:
  - action: flow
    path: launch.yaml                 # 启动
  - action: flow
    path: login.yaml                  # 老号登录
  - action: flow
    path: capture.yaml                # 采集
```

可选阶段（如新手引导，只有新号才有）建议用**独立套件**表达，而不是在 YAML 里加条件：

```yaml
# flows/<项目>/new-account-suite.yaml（示意）
name: my-game-new-account-suite
steps:
  - action: flow
    path: launch.yaml
  - action: flow
    path: register.yaml               # 一键注册
  - action: flow
    path: tutorial.yaml               # 新手引导（仅新号）
  - action: flow
    path: capture.yaml
```

- 路径相对当前流程文件所在目录解析；也可写绝对路径。
- 子流程继承父流程变量，`variables` 可覆盖；循环引用会被拒绝。
- 任一步失败即终止，父报告中的 `flow` 步骤带子流程报告路径。
- 顶层步骤加 `optional: true` 表示可选：失败（含缺少变量）时记为 `skipped` 并继续，适合「只有新号才出现的引导」「实名弹窗」等场景。
- `repeat` 的嵌套步骤同样支持 `optional: true`（失败时跳过该子步骤，重复轮次继续）；取消（`cancel_task`）不会被当成可选项吞掉。`repeat` 报告 detail 里的 `skipped` 是嵌套步骤被跳过的总次数。

## 示例模板与本地流程库

- `examples/flows/`：随仓库提交的模板（`demo.yaml`、`example-suite.yaml`、README）
- 安装时 `scripts/setup.sh` 会把 `examples/flows` 复制到 `flows/example/`
- `flows/`：本地运行库，内容不提交 Git（仅保留目录）；自己的项目流程放 `flows/<项目>/`，例如本机开发的 `flows/starwars/`

```bash
# 安装后运行模板
uv run emulens-flow flows/example/example-suite.yaml --serial <serial> --var name=demo
```

模板演示了全部动作（等待、点击、滑动、输入、按键、循环、条件点击、截图）与 `flow` 组合方式。真实项目（如 starwars rtplab 采集）的流程属于用户数据，只保留在本地 `flows/` 下。

## 边界

v1 不支持条件分支、HTTP/Shell 步骤和断言库；流程组合用 `flow`，循环用 `repeat`。外部准备与校验留在项目脚本/Makefile，runner 只做设备视觉与操作。