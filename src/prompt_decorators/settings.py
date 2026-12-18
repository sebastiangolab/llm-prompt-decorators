"""App settings (the two global shortcuts), stored in settings.json next to decorators.json.

Kept apart from decorators.json so restoring the default decorators keeps your shortcuts.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from prompt_decorators.config import replace_file

SETTINGS_FILE_NAME = "settings.json"

# Carbon modifier masks, as RegisterEventHotKey expects them.
CMD, SHIFT, OPTION, CONTROL = 256, 512, 2048, 4096
# Display order and JSON names follow the macOS convention: ⌃⌥⇧⌘.
_MODIFIERS = (("control", CONTROL, "⌃"), ("option", OPTION, "⌥"), ("shift", SHIFT, "⇧"), ("cmd", CMD, "⌘"))
# NSEvent modifier flags -> Carbon masks.
_NS_TO_CARBON = ((1 << 20, CMD), (1 << 17, SHIFT), (1 << 19, OPTION), (1 << 18, CONTROL))

_KEY_NAMES = {
    122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6", 98: "F7", 100: "F8",
    101: "F9", 109: "F10", 103: "F11", 111: "F12", 105: "F13", 107: "F14", 113: "F15",
    49: "Space", 36: "Return", 48: "Tab", 51: "Delete", 117: "Forward Delete",
    123: "←", 124: "→", 125: "↓", 126: "↑", 115: "Home", 119: "End", 116: "Page Up", 121: "Page Down",
}


@dataclass(frozen=True)
class Shortcut:
    key_code: int       # macOS virtual key code
    modifiers: int      # Carbon mask (CMD | SHIFT ...)
    key: str            # label shown to the user, e.g. "E" or "F1"

    def display(self) -> str:
        return "".join(sym for _, mask, sym in _MODIFIERS if self.modifiers & mask) + self.key


@dataclass(frozen=True)
class Settings:
    expand: Shortcut
    cheatsheet: Shortcut


DEFAULT_SETTINGS = Settings(expand=Shortcut(14, CMD | SHIFT, "E"),
                            cheatsheet=Shortcut(14, CMD | OPTION, "E"))


def shortcut_from_event(key_code: int, ns_flags: int, characters: str) -> Shortcut:
    """Build a Shortcut from a recorded key press (NSEvent keyCode, modifierFlags, charactersIgnoringModifiers)."""
    mask = 0
    for ns, carbon in _NS_TO_CARBON:
        if ns_flags & ns:
            mask |= carbon
    key = _KEY_NAMES.get(key_code) or characters.strip().upper() or f"Key {key_code}"
    return Shortcut(key_code, mask, key)


def validate(settings: Settings) -> str | None:
    """A user-readable problem with the settings, or None."""
    from quickmachotkey.constants import VirtualKey   # constants only: installs no handler

    for shortcut in (settings.expand, settings.cheatsheet):
        if not shortcut.modifiers & (CMD | CONTROL | OPTION):
            return f"{shortcut.display()}: a shortcut needs Cmd, Control or Option."
        try:
            VirtualKey(shortcut.key_code)
        except ValueError:
            return f"{shortcut.display()}: this key cannot be used in a shortcut."
    if settings.expand == settings.cheatsheet:
        return "The two shortcuts must be different."
    return None


def _shortcut_to_json(s: Shortcut) -> dict:
    return {"key_code": s.key_code,
            "modifiers": [name for name, mask, _ in _MODIFIERS if s.modifiers & mask],
            "key": s.key}


def _shortcut_from_json(data: object) -> Shortcut:
    if not isinstance(data, dict):
        raise ValueError("a shortcut must be a JSON object")
    code, names, key = data.get("key_code"), data.get("modifiers"), data.get("key")
    if not isinstance(code, int) or not isinstance(key, str) or not isinstance(names, list):
        raise ValueError('a shortcut needs "key_code", "modifiers" and "key"')
    masks = {name: mask for name, mask, _ in _MODIFIERS}
    if any(n not in masks for n in names):
        raise ValueError(f"modifiers must be among {', '.join(masks)}")
    return Shortcut(code, sum(masks[n] for n in set(names)), key)


def load_settings(path: Path) -> tuple[Settings, str | None]:
    """The saved settings, or the defaults plus an error message if the file is broken."""
    if not path.exists():
        return DEFAULT_SETTINGS, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("top level must be a JSON object")
        settings = Settings(
            expand=_shortcut_from_json(data["expand"]) if "expand" in data else DEFAULT_SETTINGS.expand,
            cheatsheet=(_shortcut_from_json(data["cheatsheet"]) if "cheatsheet" in data
                        else DEFAULT_SETTINGS.cheatsheet),
        )
        problem = validate(settings)
        if problem:
            raise ValueError(problem)
    except (OSError, ValueError) as exc:
        return DEFAULT_SETTINGS, f"Invalid settings file {path}: {exc} Using the default shortcuts."
    return settings, None


def save_settings(settings: Settings, path: Path) -> None:
    """Write the settings atomically (temp file + rename)."""
    text = json.dumps({"expand": _shortcut_to_json(settings.expand),
                       "cheatsheet": _shortcut_to_json(settings.cheatsheet)},
                      indent=2, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        replace_file(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
