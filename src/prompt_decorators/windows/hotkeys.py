"""Global hotkeys on Windows (RegisterHotKey), with the same interface as the macOS ones."""

from __future__ import annotations

from collections.abc import Callable

from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import MOD_NOREPEAT, WINDOWS
from prompt_decorators.settings import shortcut_from_virtual_key
from prompt_decorators.windows import win32
from prompt_decorators.windows.message_window import MessageWindow

_MAX_ID = 0xBFFF   # application hotkey ids are 0x0000-0xBFFF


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
        self._next_id = 1
        window.add_handler(win32.WM_HOTKEY, self._on_hotkey)

    def register(self, callback: Callable[[], None], *, virtual_key: int,
                 modifiers: int) -> Registration:
        """Bind a global hotkey; keep the returned object to unregister it.

        Raises HotkeyUnavailable when another app (or Windows) already holds the combination
        (ERROR_HOTKEY_ALREADY_REGISTERED).
        """
        hotkey_id = self._take_id()
        # MOD_NOREPEAT: holding the keys down sends one WM_HOTKEY, not a stream of them.
        if not win32.RegisterHotKey(self._window.hwnd, hotkey_id, modifiers | MOD_NOREPEAT,
                                    virtual_key):
            text = shortcut_from_virtual_key(virtual_key, modifiers).display(WINDOWS)
            raise HotkeyUnavailable(f"{text} is already used by another app.")
        self._callbacks[hotkey_id] = callback
        return Registration(self, hotkey_id)

    def _take_id(self) -> int:
        while self._next_id in self._callbacks:
            self._next_id = self._next_id % _MAX_ID + 1
        hotkey_id = self._next_id
        self._next_id = hotkey_id % _MAX_ID + 1
        return hotkey_id

    def _unregister(self, hotkey_id: int) -> None:
        if self._callbacks.pop(hotkey_id, None) is not None:
            win32.UnregisterHotKey(self._window.hwnd, hotkey_id)

    def _on_hotkey(self, wparam: int, lparam: int) -> None:
        callback = self._callbacks.get(wparam)
        if callback is not None:
            callback()
