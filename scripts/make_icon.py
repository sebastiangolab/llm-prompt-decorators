"""Draw the app icon (a speech bubble with sparkles on a gradient): packaging/AppIcon.icns for macOS
and src/prompt_decorators/assets/app.ico for Windows.

Run:  uv run python scripts/make_icon.py [preview.png]
Needs macOS (AppKit for drawing, iconutil for the .icns). Tweak the colours below and rerun.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from AppKit import (
    NSAffineTransform,
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSGradient,
    NSGraphicsContext,
    NSPNGFileType,
    NSShadow,
)

from ico import write_ico
from prompt_decorators.macos.icons import bubble_path, sparkle_path

ROOT = Path(__file__).resolve().parent.parent
ICNS = ROOT / "packaging" / "AppIcon.icns"
ICO = ROOT / "src" / "prompt_decorators" / "assets" / "app.ico"
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 256)

TOP = (0.56, 0.36, 1.00)      # violet
BOTTOM = (0.18, 0.47, 0.96)   # blue
LINES = (0.42, 0.40, 0.86)    # text lines in the bubble
GOLD = (1.00, 0.80, 0.24)     # sparkles


def _rgb(c, a=1.0):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(c[0], c[1], c[2], a)


def draw(size: int, margin: float = 100) -> NSBitmapImageRep:
    """The icon at `size` pixels; `margin` is the empty border on a 1024 canvas (macOS grid: 100)."""
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0)
    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(ctx)
    s = size / 1024.0
    # Draw on the macOS grid, scaled about the centre so the square fills 1024 - 2 * margin.
    scale = (1024 - 2 * margin) / 824
    transform = NSAffineTransform.transform()
    transform.translateXBy_yBy_(size / 2, size / 2)
    transform.scaleBy_(scale)
    transform.translateXBy_yBy_(-size / 2, -size / 2)
    transform.concat()

    # Background: the macOS icon grid's rounded square (824 pt inside a 1024 canvas).
    bg = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        ((100 * s, 100 * s), (824 * s, 824 * s)), 185 * s, 185 * s)
    NSGradient.alloc().initWithStartingColor_endingColor_(_rgb(BOTTOM), _rgb(TOP)).drawInBezierPath_angle_(bg, 90)

    shadow = NSShadow.alloc().init()
    shadow.setShadowColor_(NSColor.colorWithWhite_alpha_(0, 0.28))
    shadow.setShadowBlurRadius_(36 * s)
    shadow.setShadowOffset_((0, -14 * s))

    # The bubble with three lines of "text", the last one shorter.
    bx, by, bw, bh = 230 * s, 300 * s, 520 * s, 380 * s
    bubble = bubble_path(bx, by, bw, bh, 110 * s, 90 * s)
    NSGraphicsContext.saveGraphicsState()
    shadow.set()
    NSColor.whiteColor().set()
    bubble.fill()
    NSGraphicsContext.restoreGraphicsState()
    for i, length in enumerate((0.78, 0.78, 0.48)):
        y = by + bh - 115 * s - i * 75 * s
        line = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((bx + 90 * s, y - 17 * s), ((bw - 180 * s) * length / 0.78, 34 * s)), 17 * s, 17 * s)
        _rgb(LINES, 0.85).set()
        line.fill()

    # Sparkles over the bubble's top right corner.
    for cx, cy, r in ((735, 700, 135), (835, 545, 60)):
        NSGraphicsContext.saveGraphicsState()
        shadow.set()
        _rgb(GOLD).set()
        sparkle_path(cx * s, cy * s, r * s).fill()
        NSGraphicsContext.restoreGraphicsState()

    NSGraphicsContext.restoreGraphicsState()
    return rep


def png_bytes(rep: NSBitmapImageRep) -> bytes:
    return bytes(rep.representationUsingType_properties_(NSPNGFileType, {}))


def write_png(rep: NSBitmapImageRep, path: Path) -> None:
    path.write_bytes(png_bytes(rep))


def main(argv: list[str]) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for points in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                suffix = "" if scale == 1 else "@2x"
                write_png(draw(points * scale), iconset / f"icon_{points}x{points}{suffix}.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ICNS)], check=True)
        if len(argv) > 1:
            shutil.copyfile(iconset / "icon_512x512@2x.png", argv[1])
    print(f"Wrote {ICNS}")
    # Windows icons fill more of their square than macOS ones.
    write_ico({size: png_bytes(draw(size, margin=40)) for size in ICO_SIZES}, ICO)
    print(f"Wrote {ICO}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
