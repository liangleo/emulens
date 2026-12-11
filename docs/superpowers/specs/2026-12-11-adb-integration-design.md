# EmuLens ADB Integration（Milestone 2）设计

**日期：** 2026-12-11
**状态：** 已实施

## 意图

Milestone 2 把「能截图」升级为可长期使用的设备接入层：读取设备详情、批量截图、单设备故障隔离、明确的超时与错误。现有 `adb_capture` 只有设备列表和单张截图，`EmulatorManager` 只是薄封装。

## 目标

- 读取设备型号、分辨率、Android 版本与 SDK。
- 支持 USB 与 TCP/IP 设备（按 serial 区分，无特殊处理）。
- 多设备批量截图，单台失败不影响其他设备，结果逐台返回。
- 断连/离线设备给出明确中文错误；所有 ADB 调用有超时。
- 暴露到 CLI（`emulens-adb --info/--all`）、HTTP（`GET /devices/{serial}`）、MCP（`get_device_info`）。
- 单元测试覆盖解析、批量隔离与离线错误。

## 非目标

- 任务队列、并发调度、批量 OCR（Milestone 3）。
- 设备状态缓存或后台轮询服务：当前每次调用实时查询 adb，重复调用即刷新。
- 截图任务日志（后续按需）。
- 拆分 `device/` 子包：现有两模块足够，等 M3 再拆。

## 约束

- 仅依赖 `adb` 命令，不引入新依赖。
- 截图文件写入 `output/captures/`，文件名由 serial 安全化生成，确定性覆盖。
- 中文错误信息；错误类型沿用 `RuntimeError`。

## 方案与取舍

| 方案 | 说明 | 结论 |
|---|---|---|
| A. 扩展函数 + Manager 方法 | 在 `adb_capture` 增加纯函数，`EmulatorManager` 组合校验与批量 | **选用**：最小改动，入口层可复用 |
| B. 新建 `AdbController` 类 | 封装连接、状态、截图 | 拒绝：当前无状态可管，YAGNI |
| C. 引入 adb 第三方库 | 省去 subprocess | 拒绝：多依赖，现有调用足够 |

## 已定决策

- 设备信息：一次 `adb shell getprop` 解析 `ro.product.model`、`ro.build.version.release`、`ro.build.version.sdk`；`adb shell wm size` 解析 `Physical size: WxH`。
- `get_device_info(serial) -> {serial, model, android_version, sdk, resolution}`；缺失字段为 `None`。
- 批量截图签名 `capture_screenshots(serials, output_dir="output/captures", timeout=30) -> list[dict]`，每项为 `{serial, status: "success"|"error", path|error}`。
- serial 用于文件名时替换非 `[A-Za-z0-9._-]` 字符为 `_`（`:` → `_`）。
- 批量不预检在线状态：逐台执行并捕获异常，保证故障隔离；显式单台截图仍先 `require_device`。
- HTTP `GET /devices/{serial}` 在设备未连接时返回 404，其余错误 500。
- MCP 新增 `get_device_info(serial)`；截图+OCR 仍由 `ocr_capture` 承担。

## 接口与数据

```python
# adb_capture
list_devices() -> list[dict[str, str]]
get_device_info(serial: str) -> dict[str, str | None]
capture_screenshot(serial: str, output: str | Path, timeout: int = 30) -> Path
capture_screenshots(serials: list[str], output_dir: str | Path = "output/captures",
                    timeout: int = 30) -> list[dict]

# emulator_manager
EmulatorManager.devices(online_only=True) -> list[dict[str, str]]
EmulatorManager.require_device(serial) -> dict[str, str]
EmulatorManager.capture(serial, output) -> Path
EmulatorManager.info(serial) -> dict[str, str | None]
EmulatorManager.capture_many(serials: list[str] | None = None,
                             output_dir="output/captures") -> list[dict]
```

## 留给实现者

- 设备状态定期刷新如需后台化，在 Milestone 3/4 引入；本阶段保持无状态实时查询。
- 截图日志与保留策略（ROADMAP §10）后续实现。