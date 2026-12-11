"""OCR a local image and print the first recognized lines."""

from __future__ import annotations

from emulens.sdk import EmuLens


def main() -> None:
    client = EmuLens()
    result = client.ocr_image("tests/fixtures/test.png")
    print("text_count:", result["ocr"]["text_count"])
    print("duration_ms:", result["ocr"]["duration_ms"])
    for item in result["ocr"]["items"][:10]:
        print(f'{item["confidence"]:.3f}\t{item["text"]}')


if __name__ == "__main__":
    main()