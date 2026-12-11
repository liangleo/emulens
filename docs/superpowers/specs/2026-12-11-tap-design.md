# Tap 点击能力设计

## 目标

在现有「截图 → OCR → 定位」链路上补最后一步「操作」：把 `find_text` 得到的坐标点击到设备上，形成感知-行动闭环，供 SDK、HTTP API、MCP 三端使用。

## 范围

- `tap(serial, x, y)`：原始坐标点击。
- `tap_text(serial, keyword, mode, ignore_case, min_confidence, region)`：截图 → OCR → 定位首个匹配 → 点击其中心。
- 三端暴露：`emulens.adb_input`、HTTP `/devices/{serial}/tap`、`/devices/{serial}/tap_text`、MCP `tap`/`tap_text`、SDK `EmuLens.tap`/`tap_text`。
- 不做：swipe、长按、批量点击（后续需要再加）。

## 关键决策

- 新增 `src/emulens/adb_input.py`，复用 `adb_capture._run_adb` 与 `_safe_serial`，不把输入操作塞进截图模块。
- `tap` 执行 `adb -s <serial> shell input tap <x> <y>`，校验坐标非负整数。
- `tap_text` 复用 `capture_screenshot`、`get_ocr_engine().predict(region=...)`、`find_text_center`；未找到可点击文本时抛 `RuntimeError("未找到文本：...")`，HTTP 映射为 `404 TEXT_NOT_FOUND`。
- `tap_text` 截图保存到 `output/`（与 `/ocr/capture` 一致），返回实际点击坐标与匹配文本，便于日志与调试。
- 安全约束：serial 走现有 ADB 错误映射；仅在用户已有 adb 授权的设备上执行。

## 验收

- 单元测试覆盖：tap 命令构造、坐标校验、tap_text 命中/未命中、三端委托。
- 真实设备：在 1 台设备上执行 `tap_text`，确认点击生效且可回退。