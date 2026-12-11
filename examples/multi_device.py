"""Submit capture + OCR tasks for all online devices and wait for results."""

from __future__ import annotations

from emulens.sdk import EmuLens


def main() -> None:
    client = EmuLens()
    serials = [device["serial"] for device in client.devices()]
    if not serials:
        print("没有在线设备，请先启动模拟器或连接设备。")
        return

    task_ids = client.submit_batch(serials)
    print("submitted:", len(task_ids))

    for task_id in task_ids:
        task = client.wait(task_id, timeout=180)
        serial = (task["device"] or {}).get("serial")
        text_count = ((task["result"] or {}).get("ocr") or {}).get("text_count")
        print(f'{task["status"]}\t{serial}\ttext_count={text_count}\t{task["duration_ms"]}ms')


if __name__ == "__main__":
    main()