"""Write a Windows .ico file from PNG images (PNG-compressed entries, Windows Vista and later)."""

from __future__ import annotations

import struct
from collections.abc import Mapping
from pathlib import Path


def write_ico(images: Mapping[int, bytes], path: Path) -> None:
    """`images` maps a pixel size (16 ... 256) to that square image as PNG bytes."""
    sizes = sorted(images)
    header = struct.pack("<HHH", 0, 1, len(sizes))          # reserved, type 1 = icon, count
    offset = len(header) + 16 * len(sizes)
    entries, payloads = [], []
    for size in sizes:
        png = images[size]
        side = 0 if size >= 256 else size                  # 0 means 256
        entries.append(struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset))
        payloads.append(png)
        offset += len(png)
    path.write_bytes(header + b"".join(entries) + b"".join(payloads))
