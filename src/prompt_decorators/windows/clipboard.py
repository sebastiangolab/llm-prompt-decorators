"""The Windows clipboard: snapshot, restore, and text access for the expander.

The pure helpers at the top run anywhere; WinClipboard needs Windows.
"""

from __future__ import annotations

import ctypes
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

from prompt_decorators.expander import Snapshot

CF_TEXT, CF_BITMAP, CF_METAFILEPICT, CF_OEMTEXT, CF_PALETTE = 1, 2, 3, 7, 9
CF_UNICODETEXT, CF_ENHMETAFILE = 13, 14
CF_OWNERDISPLAY, CF_DSPBITMAP, CF_DSPMETAFILEPICT, CF_DSPENHMETAFILE = 0x80, 0x82, 0x83, 0x8E
CF_PRIVATEFIRST, CF_GDIOBJLAST = 0x200, 0x3FF
# Handles to GDI objects or owner-drawn data, not memory: they cannot be copied as bytes.
_HANDLE_FORMATS = frozenset({CF_BITMAP, CF_METAFILEPICT, CF_PALETTE, CF_ENHMETAFILE, CF_OWNERDISPLAY,
                             CF_DSPBITMAP, CF_DSPMETAFILEPICT, CF_DSPENHMETAFILE})
_HANDLE_RANGE = range(CF_PRIVATEFIRST, CF_GDIOBJLAST + 1)   # the CF_PRIVATE* and CF_GDIOBJ* ids

# Another app (clipboard history, a clipboard manager) may hold the clipboard for a moment.
_OPEN_DELAY = 0.015
_OPEN_ATTEMPTS = 10       # ~0.15 s; busy at the start of an expansion: beep, the user retries
_RESTORE_ATTEMPTS = 60    # ~1 s; giving up on restore would lose the user's clipboard
_REGISTERED_FIRST = 0xC000

# Clipboard history (Win+V), cloud clipboard and clipboard managers honour these.
EXCLUDE_FROM_MONITORS = "ExcludeClipboardContentFromMonitorProcessing"
HISTORY_FLAG = "CanIncludeInClipboardHistory"
CLOUD_FLAG = "CanUploadToCloudClipboard"
_DWORD_ZERO = b"\0\0\0\0"


def to_crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def from_crlf(text: str) -> str:
    return text.replace("\r\n", "\n")


def formats_to_keep(formats: Sequence[int]) -> list[int]:
    """The formats worth saving, in clipboard order.

    Drops handle formats and the text formats Windows makes up from CF_UNICODETEXT.
    """
    synthesized = {CF_TEXT, CF_OEMTEXT} if CF_UNICODETEXT in formats else set()
    return [f for f in formats
            if f not in _HANDLE_FORMATS and f not in _HANDLE_RANGE and f not in synthesized]


def format_key(fmt: int, name: str | None) -> str:
    """Snapshot key: a registered format's name (stable), or "#<id>" for a standard one."""
    return name if name else f"#{fmt}"


def parse_format_key(key: str, register: Callable[[str], int]) -> int:
    return int(key[1:]) if key.startswith("#") else register(key)


class ClipboardBusy(OSError):
    """Another app kept the clipboard open."""


class WinClipboard:
    """`Clipboard` backed by the Windows clipboard; `owner_hwnd` owns what we write."""

    def __init__(self, owner_hwnd: int, *, sleep: Callable[[float], None] = time.sleep) -> None:
        from prompt_decorators.windows import win32   # loads user32.dll: Windows only

        self._w = win32
        self._owner = owner_hwnd
        self._sleep = sleep

    # --- Clipboard protocol -------------------------------------------------

    def change_count(self) -> int:
        return int(self._w.GetClipboardSequenceNumber())

    def snapshot(self) -> Snapshot:
        with self._opened():
            formats, fmt = [], 0
            while fmt := self._w.EnumClipboardFormats(fmt):
                formats.append(fmt)
            entry: dict[str, bytes] = {}
            for fmt in formats_to_keep(formats):
                handle = self._w.GetClipboardData(fmt)
                data = self._read(handle) if handle else None
                if data is not None:
                    entry[format_key(fmt, self._format_name(fmt))] = data
        return [entry] if entry else []

    def restore(self, snap: Snapshot) -> None:
        with self._opened(_RESTORE_ATTEMPTS):
            self._w.EmptyClipboard()
            for entry in snap:
                for key, raw in entry.items():
                    self._put(parse_format_key(key, self._w.RegisterClipboardFormatW), raw)
            if any(snap):
                # The original is already in clipboard history: do not add it a second time.
                self._put_named(HISTORY_FLAG, _DWORD_ZERO)
                self._put_named(CLOUD_FLAG, _DWORD_ZERO)

    def get_text(self) -> str | None:
        if not self._w.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        try:
            self._open()
        except ClipboardBusy:
            return None          # the app is still writing: the caller polls again
        try:
            handle = self._w.GetClipboardData(CF_UNICODETEXT)
            ptr = self._w.GlobalLock(handle) if handle else None
            if not ptr:
                return None
            try:
                text = ctypes.wstring_at(ptr)
            finally:
                self._w.GlobalUnlock(handle)
        finally:
            self._w.CloseClipboard()
        return from_crlf(text)

    def set_text(self, text: str) -> None:
        data = (to_crlf(text) + "\0").encode("utf-16-le")
        with self._opened():
            self._w.EmptyClipboard()
            self._put(CF_UNICODETEXT, data)
            # A temporary write: keep it out of clipboard history and clipboard managers.
            self._put_named(EXCLUDE_FROM_MONITORS, b"")
            self._put_named(HISTORY_FLAG, _DWORD_ZERO)
            self._put_named(CLOUD_FLAG, _DWORD_ZERO)

    # --- helpers --------------------------------------------------------------

    def _open(self, attempts: int = _OPEN_ATTEMPTS) -> None:
        for attempt in range(attempts):
            if self._w.OpenClipboard(self._owner):
                return
            if attempt < attempts - 1:
                self._sleep(_OPEN_DELAY)
        raise ClipboardBusy("The clipboard is in use by another app.")

    @contextmanager
    def _opened(self, attempts: int = _OPEN_ATTEMPTS) -> Iterator[None]:
        self._open(attempts)
        try:
            yield
        finally:
            self._w.CloseClipboard()

    def _format_name(self, fmt: int) -> str | None:
        if fmt < _REGISTERED_FIRST:
            return None
        buffer = ctypes.create_unicode_buffer(256)
        length = self._w.GetClipboardFormatNameW(fmt, buffer, len(buffer))
        return buffer.value if length else None

    def _read(self, handle: int) -> bytes | None:
        size = self._w.GlobalSize(handle)
        ptr = self._w.GlobalLock(handle)
        if not ptr:
            return None          # not a memory handle
        try:
            return ctypes.string_at(ptr, size)
        finally:
            self._w.GlobalUnlock(handle)

    def _put(self, fmt: int, raw: bytes) -> None:
        handle = self._w.GlobalAlloc(self._w.GMEM_MOVEABLE, max(len(raw), 1))
        if not handle:
            raise MemoryError("GlobalAlloc failed")
        ptr = self._w.GlobalLock(handle)
        try:
            ctypes.memmove(ptr, raw, len(raw))
        finally:
            self._w.GlobalUnlock(handle)
        if not self._w.SetClipboardData(fmt, handle):
            self._w.GlobalFree(handle)   # on success the clipboard owns the memory

    def _put_named(self, name: str, raw: bytes) -> None:
        self._put(self._w.RegisterClipboardFormatW(name), raw)
