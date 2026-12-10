"""Cheatsheet: list of decorators with one-click copy, plus a form for adding new ones."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from prompt_decorators.config import ConfigError, add_decorator, load_config, save_config


class TextSink(Protocol):
    def set_text(self, text: str) -> None: ...


@dataclass(frozen=True)
class Row:
    tag: str            # includes the prefix, e.g. "!short"
    description: str
    instruction: str


class CheatsheetModel:
    """GUI-free state of the cheatsheet; always works on the user file on disk."""

    def __init__(self, path: Path, clipboard: TextSink) -> None:
        self._path = path
        self._clipboard = clipboard
        self.rows: list[Row] = []
        self.error: str | None = None

    def reload(self) -> str | None:
        try:
            cfg = load_config(self._path)
        except ConfigError as exc:
            self.rows, self.error = [], str(exc)
            return self.error
        self.rows = [Row(cfg.prefix + name, d.description, d.instruction)
                     for name, d in cfg.decorators.items()]
        self.error = None
        return None

    def copy_tag(self, index: int) -> str:
        text = self.rows[index].tag + " "
        self._clipboard.set_text(text)
        return text

    def add(self, name: str, description: str, instruction: str) -> str | None:
        """Add a decorator to the file; return a user-readable error, or None on success."""
        try:
            cfg = load_config(self._path)   # fresh read: keep edits made outside the app
            save_config(add_decorator(cfg, name, description, instruction), self._path)
        except (ConfigError, ValueError, OSError) as exc:
            return str(exc)
        finally:
            self.reload()
        return None
