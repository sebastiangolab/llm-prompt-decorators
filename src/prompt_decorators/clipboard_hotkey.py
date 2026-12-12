"""Global hotkey flow: select all, copy, expand !tags, paste, restore the clipboard."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from enum import Enum
from typing import Protocol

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

from prompt_decorators.config import Config, ConfigError
from prompt_decorators.parser import expand

# One dict per pasteboard item: UTI type -> raw bytes.
Snapshot = list[dict[str, bytes]]

# Convention (nspasteboard.org) telling clipboard managers to ignore this write.
TRANSIENT_TYPE = "org.nspasteboard.TransientType"


class Clipboard(Protocol):
    def change_count(self) -> int: ...
    def snapshot(self) -> Snapshot: ...
    def restore(self, snap: Snapshot) -> None: ...
    def get_text(self) -> str | None: ...
    def set_text(self, text: str) -> None: ...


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


class Key(Enum):
    SELECT_ALL = "select_all"
    COPY = "copy"
    PASTE = "paste"
    DESELECT = "deselect"


class Keyboard(Protocol):
    def wait_for_modifiers_released(self, timeout: float) -> None: ...
    def press(self, key: Key) -> None: ...


class ExpandResult(Enum):
    EXPANDED = "expanded"
    NO_TAGS = "no_tags"
    NOTHING_COPIED = "nothing_copied"


class Expander:
    """Runs one expansion in the focused text field. ConfigError propagates before any key is sent."""

    def __init__(
        self,
        clipboard: Clipboard,
        keyboard: Keyboard,
        load_config: Callable[[], Config],
        *,
        copy_timeout: float = 2.0,   # generous: a copy landing after we give up would never be undone
        paste_delay: float = 0.8,    # busy browser/Electron apps read the clipboard late
        retry_after: float = 0.5,    # an open autocomplete popup eats the first select-all
        field_is_empty: Callable[[], bool] = lambda: False,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clipboard = clipboard
        self._keyboard = keyboard
        self._load_config = load_config
        self._copy_timeout = copy_timeout
        self._paste_delay = paste_delay
        self._retry_after = retry_after
        self._field_is_empty = field_is_empty
        self._retried_at: float | None = None
        self._sleep = sleep
        self._clock = clock

    def run(self) -> ExpandResult:
        cfg = self._load_config()
        if self._field_is_empty():
            # Nothing to expand. Sending Cmd+C anyway makes native apps beep on their own.
            return ExpandResult.NOTHING_COPIED
        clip, keys = self._clipboard, self._keyboard
        keys.wait_for_modifiers_released(1.0)

        snap = clip.snapshot()
        before = clip.change_count()
        self._retried_at = None
        keys.press(Key.SELECT_ALL)
        keys.press(Key.COPY)
        changed, text = self._wait_for_copied_text(before)
        if text is None:
            if changed:
                clip.restore(snap)
            keys.press(Key.DESELECT)
            return ExpandResult.NOTHING_COPIED

        result = expand(text, cfg.instructions(), cfg.prefix)
        if result == text:
            clip.restore(snap)
            keys.press(Key.DESELECT)
            return ExpandResult.NO_TAGS

        try:
            clip.set_text(result)
            keys.press(Key.PASTE)
            self._sleep(self._paste_delay)  # the target app reads the clipboard asynchronously
        finally:
            self._wait_out_retried_copy()
            clip.restore(snap)
        return ExpandResult.EXPANDED

    def _wait_out_retried_copy(self) -> None:
        """After a retry two copies may be in flight: restore only once the second could have landed."""
        if self._retried_at is not None:
            remaining = self._retried_at + self._copy_timeout - self._clock()
            if remaining > 0:
                self._sleep(remaining)

    def _wait_for_copied_text(self, before: int) -> tuple[bool, str | None]:
        """Poll until the copy has written text. Returns (clipboard changed?, text or None)."""
        start = self._clock()
        deadline = start + self._copy_timeout
        changed = retried = False
        while True:
            if self._clipboard.change_count() != before:
                changed = True
                text = self._clipboard.get_text()
                if text is not None:   # apps clear first, then write: wait for the text itself
                    return True, text
            now = self._clock()
            if now >= deadline:
                return changed, None
            if not changed and not retried and now - start >= self._retry_after:
                # Still untouched: the first keys most likely only closed a popup. Retry
                # only now, so a slow app's copy cannot land late twice.
                retried = True
                self._retried_at = now
                self._keyboard.press(Key.SELECT_ALL)
                self._keyboard.press(Key.COPY)
            self._sleep(0.01)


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


def handle_hotkey(
    expander: Expander,
    *,
    is_trusted: Callable[[], bool],
    request_trust: Callable[[], object],
    beep: Callable[[], None],
) -> ExpandResult | None:
    """Hotkey callback body: check permission, run the expander, beep on failure. Never raises ConfigError."""
    if not is_trusted():
        request_trust()
        beep()
        return None
    try:
        result = expander.run()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        beep()
        return None
    if result is ExpandResult.NOTHING_COPIED:
        beep()
    return result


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

    def wait_for_modifiers_released(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while (CGEventSourceFlagsState(kCGEventSourceStateHIDSystemState) & _MODIFIERS
               and time.monotonic() < deadline):
            time.sleep(0.01)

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
