"""Global hotkeys on Windows (RegisterHotKey), with the same interface as the macOS ones."""

from __future__ import annotations

import ctypes
import itertools
from collections.abc import Callable

from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import MOD_NOREPEAT, WINDOWS
from prompt_decorators.settings import shortcut_from_virtual_key
from prompt_decorators.windows import win32
from prompt_decorators.windows.message_window import MessageWindow


class Registration:
    def __init__(self, owner: Hotkeys, hotkey_id: int) -> None:
        self._owner, self.id = owner, hotkey_id

    def unregister(self) -> None:
        self._owner._unregister(self.id)


class Hotkeys:
    """Registers hotkeys on a MessageWindow; WM_HOTKEY calls the matching callback."""

    def __init__(self, window: MessageWindow) -> None:
        self._window = window
        self._callbacks: dict[int, Callable[[], None]] = {}
        window.add_handler(win32.WM_HOTKEY, self._on_hotkey)

    def register(self, callback: Callable[[], None], *, virtual_key: int,
                 modifiers: int) -> Registration:
        """Bind a global hotkey; keep the returned object to unregister it.

        Raises HotkeyUnavailable when the combination cannot be registered, usually because
        another app (or Windows itself) already holds it.
        """
        hotkey_id = next(i for i in itertools.count(1) if i not in self._callbacks)
        # MOD_NOREPEAT: holding the keys down sends one WM_HOTKEY, not a stream of them.
        if not win32.RegisterHotKey(self._window.hwnd, hotkey_id, modifiers | MOD_NOREPEAT,
                                    virtual_key):
            text = shortcut_from_virtual_key(virtual_key, modifiers).display(WINDOWS)
            error = ctypes.get_last_error()
            if error == win32.ERROR_HOTKEY_ALREADY_REGISTERED:
                raise HotkeyUnavailable(f"{text} is already used by another app.")
            raise HotkeyUnavailable(f"{text} cannot be used as a shortcut (Windows error {error}).")
        self._callbacks[hotkey_id] = callback
        return Registration(self, hotkey_id)

    def _unregister(self, hotkey_id: int) -> None:
        if self._callbacks.pop(hotkey_id, None) is not None:
            win32.UnregisterHotKey(self._window.hwnd, hotkey_id)

    def _on_hotkey(self, wparam: int, lparam: int) -> None:
        callback = self._callbacks.get(wparam)
        if callback is not None:
            callback()
