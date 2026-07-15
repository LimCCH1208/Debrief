"""Remove the connected dark backdrop from the selected teacher portraits."""
from __future__ import annotations

from pathlib import Path
import sys

from PIL import Image, ImageFilter


def _background_color(image: Image.Image) -> tuple[int, int, int]:
    width, height = image.size
    samples: list[tuple[int, int, int]] = []
    for x in range(0, width, 4):
        samples.extend((image.getpixel((x, 0))[:3], image.getpixel((x, height - 1))[:3]))
    for y in range(0, height, 4):
        samples.extend((image.getpixel((0, y))[:3], image.getpixel((width - 1, y))[:3]))
    dark = [pixel for pixel in samples if max(pixel) < 22]
    chosen = dark or samples
    return tuple(sorted(pixel[channel] for pixel in chosen)[len(chosen) // 2] for channel in range(3))


def extract(input_path: Path, output_path: Path) -> None:
    source = Image.open(input_path).convert("RGBA")
    width, height = source.size
    pixels = source.load()
    background = _background_color(source)
    spans: list[tuple[int, int] | None] = []
    inset = max(18, width // 30)
    for y in range(height):
        anchors: list[int] = []
        for x in range(inset, width - inset):
            red, green, blue, _ = pixels[x, y]
            distance = sum((value - base) ** 2 for value, base in zip((red, green, blue), background))
            neutral_frame = max(red, green, blue) - min(red, green, blue) <= 10 and max(red, green, blue) < 72
            if distance > 27**2 and not neutral_frame:
                anchors.append(x)
        spans.append((min(anchors), max(anchors)) if anchors else None)

    # Bridge short rows where a black hair or jacket edge contains no bright
    # anchor. The selected portraits are single, centered busts, so each row has
    # one continuous foreground silhouette.
    for y, span in enumerate(spans):
        if span is not None:
            continue
        before = next((spans[index] for index in range(y - 1, max(-1, y - 13), -1) if spans[index]), None)
        after = next((spans[index] for index in range(y + 1, min(height, y + 13)) if spans[index]), None)
        if before and after:
            spans[y] = (min(before[0], after[0]), max(before[1], after[1]))

    smoothed: list[tuple[int, int] | None] = []
    for y, span in enumerate(spans):
        neighbors = [candidate for candidate in spans[max(0, y - 3): min(height, y + 4)] if candidate]
        if span is None or not neighbors:
            smoothed.append(None)
            continue
        lefts = sorted(candidate[0] for candidate in neighbors)
        rights = sorted(candidate[1] for candidate in neighbors)
        smoothed.append((lefts[len(lefts) // 2], rights[len(rights) // 2]))

    mask = Image.new("L", source.size, 255)
    mask_pixels = mask.load()
    for y in range(height):
        span = smoothed[y]
        for x in range(width):
            if span is None or x < span[0] or x > span[1]:
                mask_pixels[x, y] = 0

    mask = mask.filter(ImageFilter.GaussianBlur(0.7))
    source.putalpha(mask)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    source.save(output_path)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: extract_teacher_portraits.py INPUT OUTPUT")
    extract(Path(sys.argv[1]), Path(sys.argv[2]))
