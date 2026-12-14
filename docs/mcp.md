# EmuLens MCP 服务

通过 stdio 暴露本地 OCR、设备与任务能力，供 Claude Code、Codex 等 Agent 调用。

## 配置

项目根目录的 `.mcp.json` 已注册：

```json
{
  "mcpServers": {
    "emulens": {
      "command": "uv",
      "args": ["run", "emulens-mcp"]
    }
  }
}
```

手动运行：`uv run emulens-mcp`（stdio）。当前仅本机，无网络端口与鉴权。

## 模型档位

MCP 进程在启动时读取环境变量，模型在首次 OCR 时加载，因此**切换档位需要重启 MCP 服务**；工具调用本身没有模型参数。默认 medium，需要速度时在 `.mcp.json` 里给服务加 `env`：

```json
{
  "mcpServers": {
    "emulens": {
      "command": "uv",
      "args": ["run", "emulens-mcp"],
      "env": {
        "PADDLE_OCR_DET_MODEL_NAME": "PP-OCRv6_small_det",
        "PADDLE_OCR_REC_MODEL_NAME": "PP-OCRv6_small_rec"
      }
    }
  }
}
```

也可以只在启动 harness 的 shell 里 `export` 同名变量。注意 `.mcp.json` 会提交到仓库，改它是全局行为；只想本机加速时用 shell 环境变量。

多个 MCP/CLI 进程同时跑时，可以常驻 `uv run emulens-server` 并设置 `EMULENS_OCR_PROVIDER=remote`（配 `EMULENS_OCR_URL`），让所有客户端共用服务进程里的一份模型。

## 首次接入

前置条件：

- `adb` 在 `PATH` 中，且模拟器已启动（`adb devices` 能看到设备）。
- 已执行 `uv sync`；`.mcp.json` 由 harness 启动时读取，修改后需重启 harness/编辑器。
- 流程文件默认放 `flows/`（不提交），格式与示例见 [flows.md](flows.md) 和 `examples/flows/`。
- `EMULENS_FLOWS_DIR` / `EMULENS_OUTPUT_DIR` 可把流程库与输出目录固定到绝对路径；从业务工程启动 MCP 时建议设置，避免写入业务仓库。

连接后按以下顺序验证（Claude Code 中工具名为 `mcp__emulens__*`）：

```text
list_devices → get_device_info(serial) → capture_screen(serial) → ocr_image(path)
```

- `list_devices` 返回空说明 adb 或模拟器未就绪，先解决设备连接。
- 后续所有设备操作都要带 `serial`，不要假设默认设备。
- 首次 OCR 会加载模型，耗时明显偏长，属正常现象。
- 工具未出现时，先手动运行 `uv run emulens-mcp` 确认服务能启动。

Agent 首次握手时还会收到服务内置的 `instructions`（同一份要点），无需额外提示。

## 工具

| Tool | 参数 | 返回 |
|---|---|---|
| `list_devices` | — | `{devices:[...]}`（serial/state/details） |
| `get_device_info` | `serial` | 型号、分辨率、Android 版本、SDK |
| `capture_screen` | `serial, path?` | `{serial, status, path}`；传 `path` 时写入 `flows/` 内（流程参考图，必须 `.png`） |
| `ocr_image` | `path, region?` | 标准 OCR 结果 |
| `ocr_device` | `serial, region?` | 截图后识别，`device.serial` 已填充 |
| `ocr_batch` | `serials: list[str], region?` | `{status:"queued", task_ids}` |
| `find_text` | `path, keyword, mode?, ignore_case?, min_confidence?, region?` | `{keyword, matches}` |
| `find_text_coordinates` | 同上 | `{coordinates:[[x,y],...]}` |
| `tap` | `serial, x, y` | `{serial, x, y, status}` |
| `tap_text` | `serial, keyword, mode?, ignore_case?, min_confidence?, region?` | `{serial, keyword, text, x, y, status}` |
| `swipe` | `serial, x1, y1, x2, y2, duration_ms?` | `{serial, from, to, duration_ms, status}` |
| `type_text` | `serial, text` | `{serial, text, input, status}`（非 ASCII 需 ADBKeyboard） |
| `keyevent` | `serial, key` | `{serial, key, status}`（`back`/`home`/`enter`/`menu`/`tab` 或 keycode） |
| `clear_text` | `serial, count?` | `{serial, count, status}`（光标移到末尾后删除 count 个字符） |
| `launch_app` | `serial, package` | `{serial, package, component, status}` |
| `run_flow` | `path, serial, variables?` | 流程报告（步骤状态、耗时、`report_path`）；`path` 相对 `flows/` 解析 |
| `submit_flow` | `path, serial, variables?` | 后台执行流程，立即返回 `{status:"queued", task_id}`；用 `get_task_status` 取报告，适合长流程 |
| `list_flows` | — | `{flows:[...]}`（`flows/` 下的 YAML） |
| `read_flow` | `path` | `{path, content}` |
| `write_flow` | `path, content` | 写入前校验；返回 `{path, name, steps}` |
| `flow_guide` | — | 流程 YAML 速查（顶层字段、全部动作与参数、示例）；无源码环境下编写流程前先调用 |
| `promote_screen_reference` | `source, project, name` | 把 `output/` 里的候选截图复制为 `flows/<project>/screens/<name>.png`；只复制，不改 YAML、不生成侧车 |
| `read_screenshot` | `path` | 返回 PNG 图片本身（MCP Image），用于查看界面、挑参考图、排查失败；相对路径先按 `output/` 再按 `flows/` 解析 |
| `find_image` | `serial, template, threshold?` | 截图并模板匹配，返回 `{found, screenshot, match?}`；`match` 含 `confidence`、`bbox`、`center`；未命中 `found=false` |
| `tap_image` | `serial, template, threshold?` | 截图、模板匹配并点击中心；未命中报「未找到图片」；`template` 限 `flows/` 内 PNG |
| `crop_screenshot` | `source, region, project, name` | 从 `output/` 或 `flows/` 的截图裁出模板，保存为 `flows/<project>/templates/<name>.png`；只裁剪，不改 YAML |
| `get_task_status` | `task_id` | 任务 dict（状态、结果、耗时） |
| `cancel_task` | `task_id` | `{task_id, cancelled, status}`；排队任务立即取消，运行中的任务在当前步骤结束后停止（协作式，不杀线程） |

`mode`：`contains`（默认）、`exact`、`fuzzy`（相似度阈值 0.6）。`region`：`[x, y, w, h]`，只识别该区域，返回坐标仍按原图计算；用于固定 HUD 或减少误匹配。

模板匹配按原尺寸比较：模板必须与设备截图分辨率一致，换分辨率即失效；纯色模板或纯色截图不会命中。`threshold` 默认 0.8，越高越严格。

## 典型流程

```text
list_devices → capture_screen → ocr_image → find_text_coordinates
list_devices → ocr_batch → get_task_status（轮询）
ocr_device → find_text_coordinates → tap（按坐标点击）
tap_text（一步完成截图、识别、定位与点击）
capture_screen → find_text_coordinates → swipe / type_text / keyevent（滚动、输入、按键）
list_flows → read_flow → write_flow → run_flow（Agent 维护并执行测试套件）
flow_guide → write_flow → run_flow（只有 MCP 连接、读不到仓库文档时先取速查）
```

## 示例

Claude Code 中可直接说：「用 emulens 找到当前模拟器屏幕上『开始游戏』的坐标」——Agent 会依次调用 `list_devices`、`ocr_device`/`capture_screen`、`find_text_coordinates`。

也可以直接说：「点击屏幕上的『开始游戏』」——Agent 调用 `tap_text`，一步完成截图、识别、定位与点击；未找到时返回工具错误，消息以「未找到文本：」开头（HTTP API 对应 `TEXT_NOT_FOUND`），可改用 `mode="fuzzy"` 或 `ignore_case=True` 重试。

流程（测试套件）相关：「给 starwars 建一个进房流程」——Agent 用 `write_flow` 写入 `flows/starwars/*.yaml`（自动校验）、`run_flow` 执行并返回每步报告。格式见 [flows.md](flows.md)。