"""Synthetic key presses on Windows (SendInput).

Windows adds the keys the user still holds to injected ones, so the expansion waits for the
hotkey's modifiers to be released before sending Ctrl+A/C/V.
"""

from __future__ import annotations

import ctypes
import time
from collections.abc import Callable

from prompt_decorators.expander import Key

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
MODIFIER_KEYS = (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)
# An unassigned virtual key: pressing it while Alt or Win is held means their later
# release is not "alone", so it neither opens the app's menu bar nor the Start menu.
MASK_KEY = 0xE8

Event = tuple[int, bool, bool]   # (virtual key, key down?, extended key?)

_COMBOS = {Key.SELECT_ALL: 0x41, Key.COPY: 0x43, Key.PASTE: 0x56}   # A, C, V
_VK_RIGHT = 0x27


def key_events(key: Key) -> list[Event]:
    """The key-down/key-up sequence for one action."""
    if key is Key.DESELECT:   # Right Arrow: collapse the selection to its end
        return [(_VK_RIGHT, True, True), (_VK_RIGHT, False, True)]
    vk = _COMBOS[key]
    return [(VK_CONTROL, True, False), (vk, True, False), (vk, False, False),
            (VK_CONTROL, False, False)]


def _key_is_down(vk: int) -> bool:
    from prompt_decorators.windows import win32

    return bool(win32.GetAsyncKeyState(vk) & 0x8000)


def _send_input(events: list[Event]) -> None:
    from prompt_decorators.windows import win32

    inputs = (win32.INPUT * len(events))()
    for item, (vk, down, extended) in zip(inputs, events):
        item.type = win32.INPUT_KEYBOARD
        item.u.ki.wVk = vk
        item.u.ki.wScan = win32.MapVirtualKeyW(vk, win32.MAPVK_VK_TO_VSC)   # for apps reading scan codes
        item.u.ki.dwFlags = ((0 if down else win32.KEYEVENTF_KEYUP)
                             | (win32.KEYEVENTF_EXTENDEDKEY if extended else 0))
    # One call: the whole combination is injected without the user's keys in between.
    win32.SendInput(len(events), inputs, ctypes.sizeof(win32.INPUT))


class WinKeyboard:
    """`Keyboard` posting synthetic key events with SendInput."""

    def __init__(self, *, key_is_down: Callable[[int], bool] | None = None,
                 send: Callable[[list[Event]], None] | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._key_is_down = key_is_down or _key_is_down
        self._send = send or _send_input
        self._sleep = sleep
        self._clock = clock

    def wait_for_modifiers_released(self, timeout: float) -> bool:
        deadline = self._clock() + timeout
        while any(self._key_is_down(vk) for vk in MODIFIER_KEYS):
            if self._clock() >= deadline:
                return False
            self._sleep(0.01)
        return True

    def press(self, key: Key) -> None:
        self._send(key_events(key))
        self._sleep(0.02)

    def mask_modifier_release(self) -> None:
        self._send([(MASK_KEY, True, False), (MASK_KEY, False, False)])
