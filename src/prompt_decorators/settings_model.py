"""Settings window state without any GUI: the saved shortcuts and the decorators reset."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from prompt_decorators.config import restore_defaults
from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import CURRENT, Keymap
from prompt_decorators.settings import (
    Settings,
    Shortcut,
    default_settings,
    load_settings,
    save_settings,
    validate,
    warning,
)


class SettingsModel:
    """The saved shortcuts and the decorators reset.

    A new shortcut is applied (registered) before it is saved, so a shortcut that another
    app already holds is reported and never written to settings.json.
    """

    def __init__(self, settings_path: Path, decorators_path: Path, *,
                 apply: Callable[[Settings], None], on_restored: Callable[[], None],
                 keymap: Keymap = CURRENT) -> None:
        self._settings_path = settings_path
        self._decorators_path = decorators_path
        self._apply = apply
        self._on_restored = on_restored
        self.keymap = keymap
        self.settings, self.error = load_settings(settings_path, keymap)
        self.last_warning: str | None = None

    def set_shortcut(self, action: str, shortcut: Shortcut) -> str | None:
        """Apply and save a new shortcut for "expand" or "cheatsheet"; return an error or None."""
        return self._use(replace(self.settings, **{action: shortcut}))

    def reset_shortcuts(self) -> str | None:
        return self._use(default_settings(self.keymap))

    def restore_decorators(self) -> str:
        backup = restore_defaults(self._decorators_path)
        self._on_restored()
        return f"Default decorators restored. Your previous file was saved as {backup.name}."

    def _use(self, settings: Settings) -> str | None:
        problem = validate(settings, self.keymap)
        if problem:
            return problem
        old = self.settings
        try:
            self._apply(settings)
        except HotkeyUnavailable as exc:
            self._reapply(old)
            return str(exc)
        try:
            save_settings(settings, self._settings_path, self.keymap)
        except OSError as exc:
            self._reapply(old)
            return f"Cannot save settings: {exc}"
        self.settings, self.error = settings, None
        notes = (warning(s, self.keymap) for s in (settings.expand, settings.cheatsheet))
        self.last_warning = next((n for n in notes if n), None)
        return None

    def _reapply(self, settings: Settings) -> None:
        try:
            self._apply(settings)
        except HotkeyUnavailable:
            pass   # the old shortcuts were working a moment ago; keep whatever registered
