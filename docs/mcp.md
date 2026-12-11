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

## 工具

| Tool | 参数 | 返回 |
|---|---|---|
| `list_devices` | — | `{devices:[...]}`（serial/state/details） |
| `get_device_info` | `serial` | 型号、分辨率、Android 版本、SDK |
| `capture_screen` | `serial` | `{serial, status, path}` |
| `ocr_image` | `path` | 标准 OCR 结果 |
| `ocr_device` | `serial` | 截图后识别，`device.serial` 已填充 |
| `ocr_batch` | `serials: list[str]` | `{status:"queued", task_ids}` |
| `find_text` | `path, keyword, mode?, ignore_case?, min_confidence?` | `{keyword, matches}` |
| `find_text_coordinates` | 同上 | `{coordinates:[[x,y],...]}` |
| `tap` | `serial, x, y` | `{serial, x, y, status}` |
| `tap_text` | `serial, keyword, mode?, ignore_case?, min_confidence?` | `{serial, keyword, text, x, y, status}` |
| `run_flow` | `path, serial, variables?` | 流程报告（步骤状态、耗时、`report_path`） |
| `list_flows` | — | `{flows:[...]}`（`flows/` 下的 YAML） |
| `read_flow` | `path` | `{path, content}` |
| `write_flow` | `path, content` | 写入前校验；返回 `{path, name, steps}` |
| `get_task_status` | `task_id` | 任务 dict（状态、结果、耗时） |

`mode`：`contains`（默认）、`exact`、`fuzzy`（相似度阈值 0.6）。

## 典型流程

```text
list_devices → capture_screen → ocr_image → find_text_coordinates
list_devices → ocr_batch → get_task_status（轮询）
ocr_device → find_text_coordinates → tap（按坐标点击）
tap_text（一步完成截图、识别、定位与点击）
list_flows → read_flow → write_flow → run_flow（Agent 维护并执行测试套件）
```

## 示例

Claude Code 中可直接说：「用 emulens 找到当前模拟器屏幕上『开始游戏』的坐标」——Agent 会依次调用 `list_devices`、`ocr_device`/`capture_screen`、`find_text_coordinates`。

也可以直接说：「点击屏幕上的『开始游戏』」——Agent 调用 `tap_text`，一步完成截图、识别、定位与点击；未找到时返回 `TEXT_NOT_FOUND` 错误。

流程（测试套件）相关：「给 starwars 建一个进房流程」——Agent 用 `write_flow` 写入 `flows/starwars/*.yaml`（自动校验）、`run_flow` 执行并返回每步报告。格式见 [flows.md](flows.md)。