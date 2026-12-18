"""A hidden message-only window on the main thread.

It is the target of the global hotkeys (WM_HOTKEY) and the owner of our clipboard writes.
Qt's event loop dispatches every message of the thread, so messages posted to this window
reach our window procedure with plain integer arguments.
"""

from __future__ import annotations

import ctypes
import itertools
import time
import traceback
from collections.abc import Callable
from ctypes import wintypes

from prompt_decorators.windows import win32

_names = itertools.count(1)


class MessageWindow:
    def __init__(self) -> None:
        self._handlers: dict[int, Callable[[int, int], None]] = {}
        self._class_name = f"PromptDecoratorsMessageWindow{next(_names)}"
        self._instance = win32.GetModuleHandleW(None)
        # Keep the callback object referenced for the window's lifetime: if it were garbage
        # collected, Windows would call freed memory.
        self._wndproc = win32.WNDPROC(self._window_proc)
        wc = win32.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(win32.WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = self._instance
        wc.lpszClassName = self._class_name
        if not win32.RegisterClassExW(ctypes.byref(wc)):
            raise ctypes.WinError(ctypes.get_last_error())
        hwnd = win32.CreateWindowExW(0, self._class_name, "Prompt Decorators", 0, 0, 0, 0, 0,
                                     win32.HWND_MESSAGE, None, self._instance, None)
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        self.hwnd: int = hwnd

    def add_handler(self, message: int, handler: Callable[[int, int], None]) -> None:
        """Call handler(wparam, lparam) for each `message` sent to this window."""
        self._handlers[message] = handler

    def destroy(self) -> None:
        if self.hwnd:
            win32.DestroyWindow(self.hwnd)
            win32.UnregisterClassW(self._class_name, self._instance)
            self.hwnd = 0

    def _window_proc(self, hwnd, message, wparam, lparam):
        handler = self._handlers.get(message)
        if handler is None:
            return win32.DefWindowProcW(hwnd, message, wparam, lparam)
        try:
            handler(int(wparam), int(lparam))
        except Exception:   # an exception must never unwind into Windows
            traceback.print_exc()
        return 0


def pumping_sleep(seconds: float) -> None:
    """Sleep, but keep answering messages other apps send to this thread meanwhile.

    After a clipboard write our window owns the clipboard; the next app that empties it
    sends us WM_DESTROYCLIPBOARD and waits for the answer. A plain sleep would hold up
    that app's copy until we are done. Posted messages (WM_HOTKEY) stay queued for Qt.
    """
    deadline = time.monotonic() + seconds
    msg = wintypes.MSG()
    while True:
        # Peeking delivers pending sent messages; PM_QS_SENDMESSAGE takes nothing posted.
        win32.PeekMessageW(ctypes.byref(msg), None, 0, 0,
                           win32.PM_NOREMOVE | win32.PM_QS_SENDMESSAGE)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        win32.MsgWaitForMultipleObjectsEx(0, None, max(1, int(remaining * 1000)),
                                          win32.QS_SENDMESSAGE, 0)
