"""Generate assets/icon.ico (violet rounded square with a white download arrow).

Pure Python, no dependencies: renders with 4x4 supersampling and writes a
multi-size ICO with PNG-compressed images. Run: python assets/make_icon.py
"""

import os
import struct
import zlib

SIZES = [16, 24, 32, 48, 64, 128, 256]
TOP, BOTTOM = (0x8B, 0x6C, 0xFF), (0x5B, 0x3C, 0xE6)  # gradient
SS = 4  # supersampling per axis


def in_round_rect(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def in_triangle(x, y, a, b, c):
    def side(p, q):
        return (x - q[0]) * (p[1] - q[1]) - (p[0] - q[0]) * (y - q[1])
    d1, d2, d3 = side(a, b), side(b, c), side(c, a)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def in_arrow(x, y):
    return (in_round_rect(x, y, 0.43, 0.19, 0.57, 0.56, 0.035)                 # shaft
            or in_triangle(x, y, (0.25, 0.46), (0.75, 0.46), (0.5, 0.71))      # head
            or in_round_rect(x, y, 0.25, 0.78, 0.75, 0.87, 0.045))            # base line


def render(size):
    rows = []
    n = size * SS
    for py in range(size):
        row = bytearray([0])  # PNG filter byte
        for px in range(size):
            bg = fg = 0
            for sy in range(SS):
                for sx in range(SS):
                    x = (px * SS + sx + 0.5) / n
                    y = (py * SS + sy + 0.5) / n
                    if in_round_rect(x, y, 0.03, 0.03, 0.97, 0.97, 0.23):
                        if in_arrow(x, y):
                            fg += 1
                        else:
                            bg += 1
            total = SS * SS
            alpha = (bg + fg) / total
            t = py / max(size - 1, 1)
            base = [TOP[i] + (BOTTOM[i] - TOP[i]) * t for i in range(3)]
            if bg + fg:
                w = fg / (bg + fg)
                rgb = [round(base[i] * (1 - w) + 255 * w) for i in range(3)]
            else:
                rgb = [0, 0, 0]
            row += bytes(rgb + [round(alpha * 255)])
        rows.append(bytes(row))
    return png(size, b"".join(rows))


def png(size, raw):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    images = [render(s) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for s, data in zip(SIZES, images):
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    with open(out, "wb") as f:
        f.write(header + entries + b"".join(images))
    with open(out[:-4] + ".png", "wb") as f:
        f.write(images[-1])
    print("Wrote", out)


if __name__ == "__main__":
    main()
