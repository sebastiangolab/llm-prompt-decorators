"""macOS keyboard: synthetic key events and the empty-field check (Accessibility)."""

from __future__ import annotations

import time

from Quartz import (
    CGEventCreateKeyboardEvent,
    CGEventPost,
    CGEventSetFlags,
    CGEventSourceFlagsState,
    kCGEventFlagMaskAlternate,
    kCGEventFlagMaskCommand,
    kCGEventFlagMaskControl,
    kCGEventFlagMaskShift,
    kCGEventSourceStateHIDSystemState,
    kCGHIDEventTap,
)

from prompt_decorators.expander import Key

_TEXT_ROLES = ("AXTextArea", "AXTextField")


def focused_field_is_empty(timeout: float = 0.25) -> bool:
    """True only when the focused element is a native text field that is known to be empty.

    Web pages and Electron apps (elements with AXDOM* attributes) are never reported empty:
    their rich editors may expose no value even when they hold text. Any doubt means False.
    """
    from AppKit import NSWorkspace
    from ApplicationServices import (
        AXUIElementCopyAttributeNames,
        AXUIElementCopyAttributeValue,
        AXUIElementCreateApplication,
        AXUIElementSetMessagingTimeout,
        kAXFocusedUIElementAttribute,
        kAXRoleAttribute,
        kAXValueAttribute,
    )

    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    if front is None:
        return False
    # Ask the frontmost app, not the system-wide element: that one often fails with
    # kAXErrorCannotComplete (-25204) even for a plain TextEdit document.
    app = AXUIElementCreateApplication(front.processIdentifier())
    AXUIElementSetMessagingTimeout(app, timeout)   # a hung app must not freeze us
    err, element = AXUIElementCopyAttributeValue(app, kAXFocusedUIElementAttribute, None)
    if err or element is None:
        return False
    AXUIElementSetMessagingTimeout(element, timeout)
    err, names = AXUIElementCopyAttributeNames(element, None)
    if err or names is None or any(str(n).startswith("AXDOM") for n in names):
        return False
    err, role = AXUIElementCopyAttributeValue(element, kAXRoleAttribute, None)
    if err or str(role) not in _TEXT_ROLES:
        return False
    err, value = AXUIElementCopyAttributeValue(element, kAXValueAttribute, None)
    return not err and isinstance(value, str) and value == ""


# ANSI virtual key codes; assume A/C/V at their QWERTY positions (see README limitation).
_KEYS: dict[Key, tuple[int, int]] = {
    Key.SELECT_ALL: (0, kCGEventFlagMaskCommand),
    Key.COPY: (8, kCGEventFlagMaskCommand),
    Key.PASTE: (9, kCGEventFlagMaskCommand),
    Key.DESELECT: (124, 0),  # Right Arrow: collapse the selection to its end
}
_MODIFIERS = (kCGEventFlagMaskCommand | kCGEventFlagMaskShift
              | kCGEventFlagMaskAlternate | kCGEventFlagMaskControl)


class MacKeyboard:
    """`Keyboard` posting synthetic key events (requires Accessibility permission)."""

    def wait_for_modifiers_released(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while (CGEventSourceFlagsState(kCGEventSourceStateHIDSystemState) & _MODIFIERS
               and time.monotonic() < deadline):
            time.sleep(0.01)
        return True   # press() sets the flags explicitly, so held keys cannot leak in

    def press(self, key: Key) -> None:
        code, flags = _KEYS[key]
        for down in (True, False):
            event = CGEventCreateKeyboardEvent(None, code, down)
            CGEventSetFlags(event, flags)  # explicit: ignore any physically held modifiers
            CGEventPost(kCGHIDEventTap, event)
        time.sleep(0.02)
