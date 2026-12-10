"""Global hotkey flow: select all, copy, expand !tags, paste, restore the clipboard."""

from __future__ import annotations

from typing import Protocol

from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from Foundation import NSData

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
