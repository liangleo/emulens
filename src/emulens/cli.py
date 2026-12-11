from __future__ import annotations

import argparse
import json
from pathlib import Path

from emulens.ocr import get_ocr_engine


def main() -> None:
    parser = argparse.ArgumentParser(description="Run PaddleOCR on a local image")
    parser.add_argument("image", help="图片路径")
    parser.add_argument("--region", help="识别区域 x,y,w,h")
    args = parser.parse_args()

    region = None
    if args.region:
        parts = args.region.split(",")
        if len(parts) != 4:
            parser.error("--region 需要 x,y,w,h")
        try:
            region = tuple(int(part) for part in parts)
        except ValueError:
            parser.error("--region 需要 4 个整数")

    image_path = Path(args.image).expanduser()
    if not image_path.is_file():
        raise FileNotFoundError(f"测试图片不存在：{image_path.resolve()}")

    result = get_ocr_engine().predict(image_path, region=region)

    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{image_path.stem}_ocr.json"
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    print(f'识别耗时：{result["ocr"]["duration_ms"]:.1f}ms')
    print("识别文本：")
    for item in result["ocr"]["items"]:
        print(item["text"])
    print(f"JSON 结果：{json_path.resolve()}")


if __name__ == "__main__":
    main()
