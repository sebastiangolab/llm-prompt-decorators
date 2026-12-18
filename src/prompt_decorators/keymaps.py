"""How shortcuts are written on each platform: modifier masks, names, labels and defaults.

Pure data, so both tables can be tested on either system. macOS masks are Carbon's (as
RegisterEventHotKey expects them); Windows masks are RegisterHotKey's MOD_* flags.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass

# Carbon modifier masks (macOS).
CMD, SHIFT, OPTION, CONTROL = 256, 512, 2048, 4096
# RegisterHotKey modifier flags (Windows).
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 1, 2, 4, 8, 0x4000

ALTGR_WARNING = ("Ctrl+Alt shortcuts block typing AltGr characters (such as ę or €) "
                 "on many keyboard layouts.")


@dataclass(frozen=True)
class Modifier:
    name: str       # name in settings.json
    mask: int       # platform mask
    label: str      # shown to the user


@dataclass(frozen=True)
class Keymap:
    modifiers: tuple[Modifier, ...]          # in display order
    separator: str                           # between labels: "" on macOS, "+" on Windows
    required_mask: int                       # a shortcut needs at least one of these
    required_hint: str
    key_names: Mapping[int, str]             # labels for keys without a printable character
    valid_key: Callable[[int], bool]
    warn: Callable[[int], str | None]        # receives the modifier mask
    defaults: tuple[tuple[int, int, str], tuple[int, int, str]]   # expand, cheatsheet


MAC = Keymap(
    # Display order and JSON names follow the macOS convention: ⌃⌥⇧⌘.
    modifiers=(Modifier("control", CONTROL, "⌃"), Modifier("option", OPTION, "⌥"),
               Modifier("shift", SHIFT, "⇧"), Modifier("cmd", CMD, "⌘")),
    separator="",
    required_mask=CMD | CONTROL | OPTION,
    required_hint="Cmd, Control or Option",
    key_names={
        122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6", 98: "F7", 100: "F8",
        101: "F9", 109: "F10", 103: "F11", 111: "F12", 105: "F13", 107: "F14", 113: "F15",
        49: "Space", 36: "Return", 48: "Tab", 51: "Delete", 117: "Forward Delete",
        123: "←", 124: "→", 125: "↓", 126: "↑", 115: "Home", 119: "End", 116: "Page Up",
        121: "Page Down",
    },
    valid_key=lambda code: 0 <= code <= 127,    # Carbon virtual key codes
    warn=lambda mask: None,
    defaults=((14, CMD | SHIFT, "E"), (14, CMD | OPTION, "E")),
)

_WIN_KEY_NAMES = {0x70 + i: f"F{i + 1}" for i in range(24)}
_WIN_KEY_NAMES.update({
    0x20: "Space", 0x0D: "Enter", 0x09: "Tab", 0x08: "Backspace", 0x2E: "Delete", 0x2D: "Insert",
    0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down", 0x24: "Home", 0x23: "End",
    0x21: "Page Up", 0x22: "Page Down",
})
# F12 is reserved for debuggers; the rest are modifier keys on their own.
_WIN_UNUSABLE = frozenset({0x7B, 0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5})


def _altgr_warning(mask: int) -> str | None:
    # Windows reports AltGr as Ctrl+Alt: such a hotkey swallows ę, ż, € and friends.
    return ALTGR_WARNING if mask & MOD_CONTROL and mask & MOD_ALT else None


WINDOWS = Keymap(
    modifiers=(Modifier("win", MOD_WIN, "Win"), Modifier("ctrl", MOD_CONTROL, "Ctrl"),
               Modifier("alt", MOD_ALT, "Alt"), Modifier("shift", MOD_SHIFT, "Shift")),
    separator="+",
    required_mask=MOD_CONTROL | MOD_ALT | MOD_WIN,
    required_hint="Ctrl, Alt or Win",
    key_names=_WIN_KEY_NAMES,
    valid_key=lambda code: 0x08 <= code <= 0xFE and code not in _WIN_UNUSABLE,
    warn=_altgr_warning,
    # Not Ctrl+Alt+E (the Mac's Cmd+Option+E): that is AltGr+E, i.e. ę on a Polish keyboard.
    defaults=((0x45, MOD_CONTROL | MOD_SHIFT, "E"), (0x44, MOD_CONTROL | MOD_SHIFT, "D")),
)

CURRENT = WINDOWS if sys.platform == "win32" else MAC
