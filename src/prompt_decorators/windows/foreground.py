"""Which app is in front on Windows: terminals are skipped, and so is our own window."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

# In these, Ctrl+A does not select the input line (or selects the whole window).
TERMINAL_EXE_NAMES = frozenset({
    "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe", "powershell.exe",
    "pwsh.exe", "wsl.exe", "bash.exe", "mintty.exe", "wezterm-gui.exe", "alacritty.exe",
    "hyper.exe", "tabby.exe", "warp.exe", "conemu.exe", "conemu64.exe", "rio.exe", "kitty.exe",
})


def _foreground_pid() -> int | None:
    from prompt_decorators.windows import win32

    hwnd = win32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    win32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def foreground_exe() -> str | None:
    """Lower-case file name of the foreground window's program, e.g. "chrome.exe"."""
    from prompt_decorators.windows import win32

    pid = _foreground_pid()
    if pid is None:
        return None
    process = win32.OpenProcess(win32.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not process:
        return None      # e.g. an elevated app: we may not look inside
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if not win32.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)):
            return None
        return os.path.basename(buffer.value).lower()
    finally:
        win32.CloseHandle(process)


def own_window_is_active() -> bool:
    return _foreground_pid() == os.getpid()
