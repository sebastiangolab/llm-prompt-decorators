"""Cheatsheet state without any GUI: the decorators as table rows, plus copy/add/edit/delete."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from prompt_decorators.config import (
    Config,
    ConfigError,
    add_decorator,
    load_config,
    remove_decorator,
    save_config,
    update_decorator,
)


class TextSink(Protocol):
    def set_text(self, text: str) -> None: ...


@dataclass(frozen=True)
class Row:
    tag: str            # includes the prefix, e.g. "!short"
    description: str
    instruction: str


class CheatsheetModel:
    """GUI-free state of the cheatsheet; always works on the user file on disk.

    `rows` lists the saved decorators, plus at most one unsaved draft row at the end
    (see `start_draft`). Every change re-reads the file first, so edits made outside the
    app are kept.
    """

    def __init__(self, path: Path, clipboard: TextSink) -> None:
        self._path = path
        self._clipboard = clipboard
        self.prefix = "!"
        self.rows: list[Row] = []
        self.error: str | None = None
        self._draft: Row | None = None

    def reload(self) -> str | None:
        self._draft = None
        return self._load()

    def _load(self) -> str | None:
        try:
            cfg = load_config(self._path)
        except ConfigError as exc:
            self.rows, self.error = [], str(exc)
            return self.error
        self.prefix = cfg.prefix
        self.rows = [Row(cfg.prefix + name, d.description, d.instruction)
                     for name, d in cfg.decorators.items()]
        if self._draft is not None:
            self.rows.append(self._draft)
        self.error = None
        return None

    def copy_tag(self, index: int) -> str:
        text = self.rows[index].tag + " "
        self._clipboard.set_text(text)
        return text

    def is_draft(self, index: int) -> bool:
        return self._draft is not None and index == len(self.rows) - 1

    def is_untouched_draft(self, index: int) -> bool:
        """The new row is still completely empty (it disappears once the user leaves it)."""
        return self.is_draft(index) and self.rows[index] == Row("", "", "")

    def start_draft(self) -> int:
        """Append an empty row to fill in (or reuse the open one); return its index."""
        if self._draft is None:
            self._draft = Row("", "", "")
            self.rows.append(self._draft)
        return len(self.rows) - 1

    def discard_draft(self) -> None:
        if self._draft is not None:
            self._draft = None
            self.rows.pop()

    def add(self, name: str, description: str, instruction: str) -> str | None:
        """Add a decorator to the file; return a user-readable error, or None on success."""
        return self._change(lambda cfg: add_decorator(cfg, name, description, instruction))

    def edit(self, index: int, column: str, value: str) -> str | None:
        """Change one cell ("tag", "description" or "instruction"); return an error or None."""
        if column == "tag":
            value = self._strip_prefix(value)
        if self.is_draft(index):
            return self._edit_draft(column, value)
        row = self.rows[index]
        current = getattr(row, column)
        if value.strip() == (self._strip_prefix(current) if column == "tag" else current):
            return None
        field = "name" if column == "tag" else column
        return self._change(lambda cfg: update_decorator(
            cfg, self._strip_prefix(row.tag), **{field: value}))

    def delete(self, index: int) -> str | None:
        if self.is_draft(index):
            self.discard_draft()
            return None
        name = self._strip_prefix(self.rows[index].tag)
        return self._change(lambda cfg: remove_decorator(cfg, name))

    def _edit_draft(self, column: str, value: str) -> str | None:
        shown = (self.prefix + value.strip()) if column == "tag" and value.strip() else value
        self._draft = replace(self._draft, **{column: shown})
        self.rows[-1] = self._draft
        if not (self._draft.tag and self._draft.instruction.strip()):
            return None                       # keep filling in
        draft = self._draft
        self._draft = None                    # saved: becomes an ordinary row
        error = self.add(self._strip_prefix(draft.tag), draft.description, draft.instruction)
        if error:
            self._draft = draft
            self._load()
        return error

    def _strip_prefix(self, text: str) -> str:
        text = text.strip()
        return text[len(self.prefix):] if text.startswith(self.prefix) else text

    def _change(self, apply: Callable[[Config], Config]) -> str | None:
        try:
            cfg = load_config(self._path)   # fresh read: keep edits made outside the app
            save_config(apply(cfg), self._path)
        except (ConfigError, ValueError, OSError) as exc:
            return str(exc)
        finally:
            self._load()
        return None
