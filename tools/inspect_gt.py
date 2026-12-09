from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs" / "gt_check.png"


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def main() -> None:
    manifest = json.loads((DATA / "real_manifest.json").read_text(encoding="utf-8"))
    picks = manifest[:12]
    tile_w, tile_h = 480, 300
    columns = 3
    rows = (len(picks) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tile_w, rows * tile_h), "#101418")
    draw = ImageDraw.Draw(sheet)
    font = load_font(14)
    small = load_font(11)

    for index, case in enumerate(picks):
        image = Image.open(ROOT / case["image"]).convert("RGB")
        scale = min((tile_w - 16) / image.width, (tile_h - 46) / image.height)
        preview = image.resize(
            (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
            Image.LANCZOS,
        )
        ox = (index % columns) * tile_w + (tile_w - preview.width) // 2
        oy = (index // columns) * tile_h + 30
        sheet.paste(preview, (ox, oy))
        x, y, w, h = case["bbox_px"]
        box = [
            ox + x * scale,
            oy + y * scale,
            ox + (x + w) * scale,
            oy + (y + h) * scale,
        ]
        draw.rectangle(box, outline="#22d3a5", width=3)
        label = f"{case['id']} {case['data_source']}"
        draw.text(
            ((index % columns) * tile_w + 8, (index // columns) * tile_h + 6),
            label,
            fill="#e8eef5",
            font=font,
        )
        caption = case["instruction"][:52]
        draw.text(
            (ox, oy + preview.height + 2),
            caption,
            fill="#9fb0c3",
            font=small,
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(OUT, format="PNG")
    print(OUT)


if __name__ == "__main__":
    main()
