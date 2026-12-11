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
| `get_task_status` | `task_id` | 任务 dict（状态、结果、耗时） |

`mode`：`contains`（默认）、`exact`、`fuzzy`（相似度阈值 0.6）。

## 典型流程

```text
list_devices → capture_screen → ocr_image → find_text_coordinates
list_devices → ocr_batch → get_task_status（轮询）
```

## 示例

Claude Code 中可直接说：「用 emulens 找到当前模拟器屏幕上『开始游戏』的坐标」——Agent 会依次调用 `list_devices`、`ocr_device`/`capture_screen`、`find_text_coordinates`。