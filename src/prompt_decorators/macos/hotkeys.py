"""macOS global hotkeys through quickmachotkey (Carbon RegisterEventHotKey)."""

from __future__ import annotations

from collections.abc import Callable

# Carbon virtual key / modifier values (as in quickmachotkey.constants; kept as plain ints
# so importing this module does not install quickmachotkey's Carbon event handler).
_kVK_ANSI_E, _CMD, _SHIFT, _OPTION = 14, 256, 512, 2048
EXPAND_HOTKEY = (_kVK_ANSI_E, _CMD | _SHIFT)        # Cmd+Shift+E
CHEATSHEET_HOTKEY = (_kVK_ANSI_E, _CMD | _OPTION)   # Cmd+Option+E


def register_hotkey(callback: Callable[[], None], *, virtual_key: int = EXPAND_HOTKEY[0],
                    modifiers: int | None = None) -> object:
    """Bind a global hotkey (default Cmd+Shift+E); keep the returned object alive.

    Needs a running main run loop.
    """
    from quickmachotkey import quickHotKey  # imported lazily: installs a Carbon handler
    from quickmachotkey.constants import ModifierKey, VirtualKey

    def handler() -> None:  # a plain function: quickmachotkey sets attributes on it
        callback()

    mask = EXPAND_HOTKEY[1] if modifiers is None else modifiers
    return quickHotKey(virtualKey=VirtualKey(virtual_key), modifierMask=ModifierKey(mask))(handler)
