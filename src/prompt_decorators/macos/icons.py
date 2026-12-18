"""Shapes of the app's mark, a speech bubble with a sparkle, shared by the menu bar icon
and scripts/make_icon.py (the app icon)."""

from __future__ import annotations

from AppKit import NSBezierPath, NSColor, NSCompositingOperationClear, NSGraphicsContext, NSImage

MENU_BAR_SIZE = 18.0


def bubble_path(x: float, y: float, w: float, h: float, radius: float, tail: float) -> NSBezierPath:
    """A rounded speech bubble whose body spans (x, y, w, h), with a tail at the bottom left.

    One closed outline, so it can be both filled and stroked cleanly.
    """
    r = radius
    p = NSBezierPath.bezierPath()
    p.moveToPoint_((x + r + tail * 1.4, y))                  # right foot of the tail
    p.lineToPoint_((x + w - r, y))
    p.appendBezierPathWithArcFromPoint_toPoint_radius_((x + w, y), (x + w, y + r), r)
    p.lineToPoint_((x + w, y + h - r))
    p.appendBezierPathWithArcFromPoint_toPoint_radius_((x + w, y + h), (x + w - r, y + h), r)
    p.lineToPoint_((x + r, y + h))
    p.appendBezierPathWithArcFromPoint_toPoint_radius_((x, y + h), (x, y + h - r), r)
    p.lineToPoint_((x, y + r))
    p.appendBezierPathWithArcFromPoint_toPoint_radius_((x, y), (x + r, y), r)
    p.lineToPoint_((x + r * 0.55, y - tail))                 # tail tip
    p.closePath()
    p.setLineJoinStyle_(1)   # round
    return p


def sparkle_path(cx: float, cy: float, radius: float) -> NSBezierPath:
    """A four-pointed sparkle with concave sides."""
    p = NSBezierPath.bezierPath()
    tips = ((cx, cy + radius), (cx + radius, cy), (cx, cy - radius), (cx - radius, cy))
    pinch = radius * 0.28
    p.moveToPoint_(tips[0])
    for i in range(1, 5):
        a, b = tips[i - 1], tips[i % 4]
        # Pull each side towards the centre for the concave star shape.
        ctrl = (cx + (a[0] + b[0] - 2 * cx) * pinch / radius, cy + (a[1] + b[1] - 2 * cy) * pinch / radius)
        p.curveToPoint_controlPoint1_controlPoint2_(b, ctrl, ctrl)
    p.closePath()
    return p


def _draw_menu_bar(rect) -> bool:
    NSColor.blackColor().set()
    bubble = bubble_path(1.5, 4.0, 13.0, 9.5, 3.0, 2.2)
    bubble.setLineWidth_(1.5)
    bubble.stroke()
    # Cut a gap around the sparkle so it stands apart from the bubble's corner.
    context = NSGraphicsContext.currentContext()
    context.saveGraphicsState()
    context.setCompositingOperation_(NSCompositingOperationClear)
    sparkle_path(14.0, 13.5, 5.2).fill()
    context.restoreGraphicsState()
    sparkle_path(14.0, 13.5, 3.8).fill()
    return True


def menu_bar_image() -> NSImage:
    """The status item's template image (macOS tints it for light and dark menu bars)."""
    image = NSImage.imageWithSize_flipped_drawingHandler_(
        (MENU_BAR_SIZE, MENU_BAR_SIZE), False, _draw_menu_bar)
    image.setTemplate_(True)
    image.setAccessibilityDescription_("Prompt Decorators")
    return image
