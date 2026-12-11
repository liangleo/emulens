"""Capture one device, OCR it and locate a keyword."""

from __future__ import annotations

from emulens.sdk import EmuLens


def main() -> None:
    client = EmuLens()
    devices = client.devices()
    if not devices:
        print("没有在线设备，请先启动模拟器或连接设备。")
        return

    serial = devices[0]["serial"]
    print("device:", client.device_info(serial))

    image = client.capture(serial)
    result = client.ocr_image(image, device={"serial": serial})
    print("text_count:", result["ocr"]["text_count"])
    print("first lines:", [item["text"] for item in result["ocr"]["items"][:5]])

    keyword = input("要查找的关键词（回车跳过）: ").strip()
    if keyword:
        print("matches:", client.find_text(image, keyword))
        print("centers:", client.find_text_coordinates(image, keyword))


if __name__ == "__main__":
    main()