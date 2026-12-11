# ADBKeyboard

本目录包含 [ADBKeyboard](https://github.com/senzhk/ADBKeyBoard) APK（debug 版本，
对应上游 [v2.5-dev](https://github.com/senzhk/ADBKeyBoard/tree/v2.5-dev)），用于通过
`adb` 广播输入中文等非 ASCII 文本（Android 自带 `input text` 只支持 ASCII）。

- 上游仓库：<https://github.com/senzhk/ADBKeyBoard>（MIT License）
- 文件：`ADBKeyboard.apk`（v2.5-dev debug 构建，2026-12-11；上游 tag `v2.5-dev` = `65874bf`）

> release 与 debug 构建签名不同，直接覆盖安装会报
> `INSTALL_FAILED_UPDATE_INCOMPATIBLE`；安装脚本会自动卸载旧版后重装。

## 安装

```bash
bash scripts/setup-adbkeyboard.sh <serial>
```

脚本依次执行：安装 APK → `ime enable` → `ime set`，并打印当前输入法。
部分模拟器（如雷电）`ime set` 不生效，脚本会自动改用 `settings put secure
default_input_method` 写入。

## 手动步骤

```bash
adb -s <serial> install -r examples/ime/ADBKeyboard.apk
adb -s <serial> shell ime enable com.android.adbkeyboard/.AdbIME
adb -s <serial> shell ime set com.android.adbkeyboard/.AdbIME
adb -s <serial> shell ime list -s
```

## 使用

`emulens.adb_input.type_text` 检测到非 ASCII 文本时会自动发送：

```bash
adb -s <serial> shell am broadcast -a ADB_INPUT_TEXT --es msg '中文'
```

前提是 ADBKeyboard 已安装且为当前输入法；未安装时 `type_text` 会抛出明确错误。

## 恢复默认输入法

```bash
adb -s <serial> shell ime set com.android.inputmethod.pinyin/.InputService
```