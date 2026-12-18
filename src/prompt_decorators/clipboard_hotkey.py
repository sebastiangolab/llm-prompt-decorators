"""macOS side of the hotkey flow: pasteboard, synthetic key events and the global hotkey."""

from __future__ import annotations

import time
from collections.abc import Callable

from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from Foundation import NSData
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

from prompt_decorators.expander import (  # noqa: F401  (re-exported for the Mac modules)
    Clipboard,
    ExpandResult,
    Expander,
    Key,
    Keyboard,
    Snapshot,
    handle_hotkey,
)

# Convention (nspasteboard.org) telling clipboard managers to ignore this write.
TRANSIENT_TYPE = "org.nspasteboard.TransientType"


class MacClipboard:
    """`Clipboard` backed by an NSPasteboard (the general one unless given another)."""

    def __init__(self, pasteboard=None) -> None:
        self._pb = pasteboard or NSPasteboard.generalPasteboard()

    def change_count(self) -> int:
        return int(self._pb.changeCount())

    def snapshot(self) -> Snapshot:
        snap: Snapshot = []
        for item in self._pb.pasteboardItems() or []:
            entry: dict[str, bytes] = {}
            for uti in item.types():
                data = item.dataForType_(uti)
                if data is not None:
                    entry[str(uti)] = bytes(data)
            snap.append(entry)
        return snap

    def restore(self, snap: Snapshot) -> None:
        self._pb.clearContents()
        items = []
        for entry in snap:
            item = NSPasteboardItem.alloc().init()
            for uti, raw in entry.items():
                item.setData_forType_(NSData.dataWithBytes_length_(raw, len(raw)), uti)
            items.append(item)
        if items:
            self._pb.writeObjects_(items)

    def get_text(self) -> str | None:
        text = self._pb.stringForType_(NSPasteboardTypeString)
        return None if text is None else str(text)

    def set_text(self, text: str) -> None:
        item = NSPasteboardItem.alloc().init()
        item.setString_forType_(text, NSPasteboardTypeString)
        item.setData_forType_(NSData.data(), TRANSIENT_TYPE)
        self._pb.clearContents()
        self._pb.writeObjects_([item])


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


# Carbon virtual key / modifier values (as in quickmachotkey.constants; kept as plain ints
# so importing this module does not install quickmachotkey's Carbon event handler).
_kVK_ANSI_E, _CMD, _SHIFT, _OPTION = 14, 256, 512, 2048
EXPAND_HOTKEY = (_kVK_ANSI_E, _CMD | _SHIFT)        # Cmd+Shift+E
CHEATSHEET_HOTKEY = (_kVK_ANSI_E, _CMD | _OPTION)   # Cmd+Option+E


def register_hotkey(callback: Callable[[], None], *, virtual_key: int = EXPAND_HOTKEY[0],
                    modifiers: int | None = None) -> object:
    """Bind a global hotkey (default Cmd+Shift+E); keep the returned object alive.

    Needs a running main run loop.
    """
    from quickmachotkey import quickHotKey  # imported lazily: installs a Carbon handler
    from quickmachotkey.constants import ModifierKey, VirtualKey

    def handler() -> None:  # a plain function: quickmachotkey sets attributes on it
        callback()

    mask = EXPAND_HOTKEY[1] if modifiers is None else modifiers
    return quickHotKey(virtualKey=VirtualKey(virtual_key), modifierMask=ModifierKey(mask))(handler)
