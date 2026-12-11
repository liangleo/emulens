#!/usr/bin/env bash
# 安装并启用 ADBKeyboard（用于中文等非 ASCII 文本输入）
set -euo pipefail
cd "$(dirname "$0")/.."

if [ $# -lt 1 ]; then
  echo "用法: $0 <serial>（例如 192.168.10.26:5555）"
  exit 1
fi
SERIAL="$1"
APK="examples/ime/ADBKeyboard.apk"

if [ ! -f "$APK" ]; then
  cat <<EOF
缺少 $APK

下载（MIT 开源）：https://github.com/senzhk/ADBKeyBoard/raw/master/ADBKeyboard.apk
保存到：$(pwd)/$APK
然后重新运行：$0 $SERIAL
EOF
  exit 1
fi

OUT=$(adb -s "$SERIAL" install -r "$APK" 2>&1) || true
echo "$OUT"
case "$OUT" in
  *INSTALL_FAILED_UPDATE_INCOMPATIBLE*)
    echo "签名与已安装版本不一致，卸载旧版后重装"
    adb -s "$SERIAL" uninstall com.android.adbkeyboard >/dev/null 2>&1 || true
    adb -s "$SERIAL" install "$APK"
    ;;
  *Success*) ;;
  *)
    echo "安装失败：$OUT"
    exit 1
    ;;
esac
# 首次 enable 可能因安装后扫描延迟失败，重试一次
adb -s "$SERIAL" shell ime enable com.android.adbkeyboard/.AdbIME >/dev/null 2>&1 \
  || { sleep 1; adb -s "$SERIAL" shell ime enable com.android.adbkeyboard/.AdbIME; }

if ! adb -s "$SERIAL" shell ime set com.android.adbkeyboard/.AdbIME; then
  echo "ime set 未生效，改用 secure settings 写入默认输入法"
  CURRENT=$(adb -s "$SERIAL" shell settings get secure enabled_input_methods | tr -d '\r')
  case "$CURRENT" in
    *com.android.adbkeyboard/.AdbIME*) ;;
    "" | "null")
      adb -s "$SERIAL" shell settings put secure enabled_input_methods "com.android.adbkeyboard/.AdbIME"
      ;;
    *)
      adb -s "$SERIAL" shell settings put secure enabled_input_methods "$CURRENT:com.android.adbkeyboard/.AdbIME"
      ;;
  esac
  adb -s "$SERIAL" shell settings put secure default_input_method com.android.adbkeyboard/.AdbIME
fi

echo
echo "当前默认输入法：$(adb -s "$SERIAL" shell settings get secure default_input_method | tr -d '\r')"
echo "type_text 遇到中文会自动走 ADB_INPUT_TEXT 广播。"
echo "恢复默认输入法：adb -s $SERIAL shell ime set com.android.inputmethod.pinyin/.InputService"