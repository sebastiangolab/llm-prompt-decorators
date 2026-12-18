"""WinClipboard against this machine's real clipboard (CI only: PD_REAL_CLIPBOARD=1)."""

import ctypes
import os
import threading
import time

import pytest

from prompt_decorators.windows import win32
from prompt_decorators.windows.clipboard import ClipboardBusy, WinClipboard
from prompt_decorators.windows.message_window import MessageWindow

pytestmark = pytest.mark.skipif(os.environ.get("PD_REAL_CLIPBOARD") != "1",
                                reason="uses the real clipboard; set PD_REAL_CLIPBOARD=1")

EXCLUDE = "ExcludeClipboardContentFromMonitorProcessing"
NO_HISTORY = "CanIncludeInClipboardHistory"
NO_CLOUD = "CanUploadToCloudClipboard"


@pytest.fixture
def clip():
    window = MessageWindow()
    yield WinClipboard(window.hwnd)
    window.destroy()


def available(name):
    return bool(win32.IsClipboardFormatAvailable(win32.RegisterClipboardFormatW(name)))


def raw_unicode_text():
    assert win32.OpenClipboard(None)
    try:
        handle = win32.GetClipboardData(win32.CF_UNICODETEXT)
        ptr = win32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(ptr)
        finally:
            win32.GlobalUnlock(handle)
    finally:
        win32.CloseClipboard()


def test_set_and_get_text_round_trip(clip):
    clip.set_text("Jak działa 🤔\nline 2")
    assert clip.get_text() == "Jak działa 🤔\nline 2"


def test_set_text_writes_crlf_and_exclusion_formats(clip):
    clip.set_text("a\nb")
    assert raw_unicode_text() == "a\r\nb"
    assert available(EXCLUDE) and available(NO_HISTORY) and available(NO_CLOUD)


def test_change_count_increases_on_write(clip):
    before = clip.change_count()
    clip.set_text("x")
    assert clip.change_count() != before


def test_snapshot_and_restore_keep_text_and_a_custom_format(clip):
    clip.restore([{"#13": "original\0".encode("utf-16-le"), "PromptDecoratorsTest": b"\x00\x01raw"}])
    snap = clip.snapshot()
    clip.set_text("other")
    clip.restore(snap)
    assert clip.get_text() == "original"
    assert clip.snapshot()[0]["PromptDecoratorsTest"] == b"\x00\x01raw"


def test_restore_marks_content_as_not_for_history(clip):
    clip.restore([{"#13": "kept\0".encode("utf-16-le")}])
    assert available(NO_HISTORY) and available(NO_CLOUD)
    assert not available(EXCLUDE)


def test_get_text_is_none_without_text(clip):
    clip.restore([{"PromptDecoratorsTest": b"x"}])
    assert clip.get_text() is None


def test_open_retries_then_raises_clipboard_busy(clip):
    clip.set_text("before")
    opened, release = threading.Event(), threading.Event()

    def hold():   # another thread keeps the clipboard open, like a clipboard manager
        win32.OpenClipboard(None)
        opened.set()
        release.wait(5)
        win32.CloseClipboard()

    holder = threading.Thread(target=hold)
    holder.start()
    opened.wait(5)
    try:
        with pytest.raises(ClipboardBusy):
            clip.restore([{"#13": "after\0".encode("utf-16-le")}])
        assert clip.get_text() is None          # busy: no text can be read either
    finally:
        release.set()
        holder.join()
    assert clip.get_text() == "before"


def test_restore_waits_while_another_app_briefly_holds_the_clipboard(clip):
    """Giving up on restore loses the user's clipboard, so it waits longer than a snapshot."""
    opened = threading.Event()

    def hold_briefly():   # e.g. clipboard history reading our write
        win32.OpenClipboard(None)
        opened.set()
        time.sleep(0.4)
        win32.CloseClipboard()

    holder = threading.Thread(target=hold_briefly)
    holder.start()
    opened.wait(5)
    try:
        clip.restore([{"#13": "kept\0".encode("utf-16-le")}])
    finally:
        holder.join()
    assert clip.get_text() == "kept"
