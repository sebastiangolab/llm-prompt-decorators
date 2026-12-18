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
from prompt_decorators.keymaps import (  # noqa: F401  (Carbon masks re-exported for the Mac code)
    CMD,
    CONTROL,
    CURRENT,
    MAC,
    OPTION,
    SHIFT,
    WINDOWS,
    Keymap,
)

SETTINGS_FILE_NAME = "settings.json"

# NSEvent modifier flags -> Carbon masks.
_NS_TO_CARBON = ((1 << 20, CMD), (1 << 17, SHIFT), (1 << 19, OPTION), (1 << 18, CONTROL))


@dataclass(frozen=True)
class Shortcut:
    key_code: int       # macOS virtual key code, or a Windows virtual key
    modifiers: int      # platform mask (Carbon on macOS, MOD_* on Windows)
    key: str            # label shown to the user, e.g. "E" or "F1"

    def display(self, keymap: Keymap = CURRENT) -> str:
        labels = [m.label for m in keymap.modifiers if self.modifiers & m.mask]
        return keymap.separator.join([*labels, self.key])


@dataclass(frozen=True)
class Settings:
    expand: Shortcut
    cheatsheet: Shortcut


def default_settings(keymap: Keymap = CURRENT) -> Settings:
    expand, cheatsheet = keymap.defaults
    return Settings(expand=Shortcut(*expand), cheatsheet=Shortcut(*cheatsheet))


DEFAULT_SETTINGS = default_settings()


def shortcut_from_event(key_code: int, ns_flags: int, characters: str) -> Shortcut:
    """Build a macOS Shortcut from a recorded key press (NSEvent keyCode, modifierFlags, charactersIgnoringModifiers)."""
    mask = 0
    for ns, carbon in _NS_TO_CARBON:
        if ns_flags & ns:
            mask |= carbon
    key = MAC.key_names.get(key_code) or characters.strip().upper() or f"Key {key_code}"
    return Shortcut(key_code, mask, key)


def shortcut_from_virtual_key(vk: int, mods: int) -> Shortcut:
    """Build a Windows Shortcut from a virtual key and a MOD_* mask."""
    key = WINDOWS.key_names.get(vk) or (chr(vk) if 0x30 <= vk <= 0x5A else f"Key {vk}")
    return Shortcut(vk, mods, key)


def validate(settings: Settings, keymap: Keymap = CURRENT) -> str | None:
    """A user-readable problem with the settings, or None."""
    for shortcut in (settings.expand, settings.cheatsheet):
        if not shortcut.modifiers & keymap.required_mask:
            return f"{shortcut.display(keymap)}: a shortcut needs {keymap.required_hint}."
        if not keymap.valid_key(shortcut.key_code):
            return f"{shortcut.display(keymap)}: this key cannot be used in a shortcut."
    if settings.expand == settings.cheatsheet:
        return "The two shortcuts must be different."
    return None


def warning(shortcut: Shortcut, keymap: Keymap = CURRENT) -> str | None:
    """A caution about a valid shortcut (e.g. Ctrl+Alt on Windows), or None."""
    return keymap.warn(shortcut.modifiers)


def _shortcut_to_json(s: Shortcut, keymap: Keymap) -> dict:
    return {"key_code": s.key_code,
            "modifiers": [m.name for m in keymap.modifiers if s.modifiers & m.mask],
            "key": s.key}


def _shortcut_from_json(data: object, keymap: Keymap) -> Shortcut:
    if not isinstance(data, dict):
        raise ValueError("a shortcut must be a JSON object")
    code, names, key = data.get("key_code"), data.get("modifiers"), data.get("key")
    if not isinstance(code, int) or not isinstance(key, str) or not isinstance(names, list):
        raise ValueError('a shortcut needs "key_code", "modifiers" and "key"')
    masks = {m.name: m.mask for m in keymap.modifiers}
    if any(n not in masks for n in names):
        raise ValueError(f"modifiers must be among {', '.join(masks)}")
    return Shortcut(code, sum(masks[n] for n in set(names)), key)


def load_settings(path: Path, keymap: Keymap = CURRENT) -> tuple[Settings, str | None]:
    """The saved settings, or the defaults plus an error message if the file is broken."""
    defaults = default_settings(keymap)
    if not path.exists():
        return defaults, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("top level must be a JSON object")
        settings = Settings(
            expand=(_shortcut_from_json(data["expand"], keymap) if "expand" in data
                    else defaults.expand),
            cheatsheet=(_shortcut_from_json(data["cheatsheet"], keymap) if "cheatsheet" in data
                        else defaults.cheatsheet),
        )
        problem = validate(settings, keymap)
        if problem:
            raise ValueError(problem)
    except (OSError, ValueError) as exc:
        return defaults, f"Invalid settings file {path}: {exc} Using the default shortcuts."
    return settings, None


def save_settings(settings: Settings, path: Path, keymap: Keymap = CURRENT) -> None:
    """Write the settings atomically (temp file + rename)."""
    text = json.dumps({"expand": _shortcut_to_json(settings.expand, keymap),
                       "cheatsheet": _shortcut_to_json(settings.cheatsheet, keymap)},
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
