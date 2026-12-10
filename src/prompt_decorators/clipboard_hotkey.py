"""Global hotkey flow: select all, copy, expand !tags, paste, restore the clipboard."""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import Enum
from typing import Protocol

from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from Foundation import NSData

from prompt_decorators.config import Config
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
        copy_timeout: float = 0.5,
        paste_delay: float = 0.4,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clipboard = clipboard
        self._keyboard = keyboard
        self._load_config = load_config
        self._copy_timeout = copy_timeout
        self._paste_delay = paste_delay
        self._sleep = sleep
        self._clock = clock

    def run(self) -> ExpandResult:
        cfg = self._load_config()
        clip, keys = self._clipboard, self._keyboard
        keys.wait_for_modifiers_released(1.0)

        snap = clip.snapshot()
        before = clip.change_count()
        keys.press(Key.SELECT_ALL)
        keys.press(Key.COPY)
        if not self._wait_for_copy(before):
            keys.press(Key.DESELECT)        # clipboard never changed: nothing to restore
            return ExpandResult.NOTHING_COPIED

        text = clip.get_text()
        if text is None:
            clip.restore(snap)
            keys.press(Key.DESELECT)
            return ExpandResult.NOTHING_COPIED

        result = expand(text, cfg.instructions(), cfg.prefix)
        if result == text:
            clip.restore(snap)
            keys.press(Key.DESELECT)
            return ExpandResult.NO_TAGS

        clip.set_text(result)
        keys.press(Key.PASTE)
        self._sleep(self._paste_delay)      # the target app reads the clipboard asynchronously
        clip.restore(snap)
        return ExpandResult.EXPANDED

    def _wait_for_copy(self, before: int) -> bool:
        deadline = self._clock() + self._copy_timeout
        while self._clipboard.change_count() == before:
            if self._clock() >= deadline:
                return False
            self._sleep(0.01)
        return True
