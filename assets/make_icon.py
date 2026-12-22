"""Generate assets/icon.ico and icon.png: the mascot on a violet rounded tile.

Needs Pillow. Run: python assets/make_icon.py
"""

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
TOP, BOTTOM = (0xB9, 0xA8, 0xFF), (0x62, 0x44, 0xE8)  # tile gradient
# Part of mascot.png to show, as (centre x, width). Small icons zoom in a little.
WIDE, CLOSE = (575, 1030), (590, 930)
BIG = 1024


def render(size):
    center, width = CLOSE if size <= 32 else WIDE
    tile = Image.new("RGBA", (1, BIG))
    for y in range(BIG):
        t = y / (BIG - 1)
        tile.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)) + (255,))
    tile = tile.resize((BIG, BIG))

    mascot = Image.open(os.path.join(HERE, "mascot.png")).convert("RGBA")
    scale = BIG / width
    mascot = mascot.resize((round(mascot.width * scale), round(mascot.height * scale)), Image.LANCZOS)
    layer = Image.new("RGBA", (BIG, BIG))
    layer.paste(mascot, (round(BIG / 2 - center * scale), BIG - mascot.height))  # stands on the bottom edge
    tile.alpha_composite(layer)

    margin = 0 if size <= 32 else round(BIG * 0.02)
    mask = Image.new("L", (BIG, BIG), 0)
    ImageDraw.Draw(mask).rounded_rectangle([margin, margin, BIG - 1 - margin, BIG - 1 - margin],
                                           round(BIG * 0.23), fill=255)
    tile.putalpha(mask)
    # A light rim, so the dark fur doesn't melt into dark backgrounds
    rim = Image.new("RGBA", (BIG, BIG))
    ImageDraw.Draw(rim).rounded_rectangle([margin, margin, BIG - 1 - margin, BIG - 1 - margin],
                                          round(BIG * 0.23), outline=TOP + (170,), width=round(BIG * 0.018))
    tile.alpha_composite(rim)
    return tile.resize((size, size), Image.LANCZOS)


def main():
    images = [render(s) for s in SIZES]
    images[-1].save(os.path.join(HERE, "icon.ico"), sizes=[(s, s) for s in SIZES], append_images=images[:-1])
    render(512).save(os.path.join(HERE, "icon.png"), optimize=True)
    print("Wrote icon.ico and icon.png")


if __name__ == "__main__":
    main()
