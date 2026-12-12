"""Cheatsheet: an editable table of decorators; copy, add, edit and delete tags."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

import objc
from Foundation import NSIndexSet
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSApp,
    NSBackingStoreBuffered,
    NSBezelBorder,
    NSButton,
    NSColor,
    NSFont,
    NSLineBreakByTruncatingTail,
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSObject,
    NSScrollView,
    NSTableColumn,
    NSTableView,
    NSTextField,
    NSViewHeightSizable,
    NSViewMaxYMargin,
    NSViewMinXMargin,
    NSViewWidthSizable,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskTitled,
)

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


# Autoresizing: the table grows with the window; the buttons stay glued to the bottom.
_WIDTH, _HEIGHT = NSViewWidthSizable, NSViewHeightSizable
_TOP_MARGIN, _LEFT_MARGIN = NSViewMaxYMargin, NSViewMinXMargin
_COLUMNS = (("tag", "Tag", 110), ("description", "Description", 200), ("instruction", "Instruction", 360))
_HINT = "Double-click a cell to edit it. Cmd+C copies the selected tag, Delete removes it."
_DRAFT_HINT = "Fill in the tag name and instruction; the new tag is saved once both are set."


def _confirm_with_alert(question: str) -> bool:
    alert = NSAlert.alloc().init()
    alert.setMessageText_(question)
    alert.setInformativeText_("This cannot be undone.")
    delete = alert.addButtonWithTitle_("Delete")
    delete.setHasDestructiveAction_(True)
    alert.addButtonWithTitle_("Cancel")
    return alert.runModal() == NSAlertFirstButtonReturn


_DELETE_KEYS = (51, 117)   # ⌫ (Backspace) and forward delete (fn+⌫)


class _CheatsheetTable(NSTableView):
    """Table that answers Edit > Copy (Cmd+C) with the selected tag and the delete keys
    with deleting it (after a confirmation)."""

    owner = None

    def copy_(self, sender):
        if self.owner is not None:
            self.owner.copy_selected()

    def keyDown_(self, event):
        # Only reached while no cell is being edited: an open cell editor gets the keys first.
        if (self.owner is not None and event.keyCode() in _DELETE_KEYS
                and not event.modifierFlags() & 0x1E0000):   # no ⇧⌃⌥⌘
            self.owner.delete_selected()
            return
        objc.super(_CheatsheetTable, self).keyDown_(event)


class _Bridge(NSObject):
    """Objective-C side of the window: table data source/delegate and button/menu targets."""

    def initWithOwner_(self, owner):
        self = objc.super(_Bridge, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def numberOfRowsInTableView_(self, table):
        return len(self.owner.model.rows)

    def tableView_objectValueForTableColumn_row_(self, table, column, row):
        return getattr(self.owner.model.rows[row], str(column.identifier()))

    def tableView_setObjectValue_forTableColumn_row_(self, table, value, column, row):
        self.owner.cell_edited(row, str(column.identifier()), "" if value is None else str(value))

    def tableView_toolTipForCell_rect_tableColumn_row_mouseLocation_(
            self, table, cell, rect, column, row, location):
        return self.owner.tooltip_for_row(row), rect

    def tableViewSelectionDidChange_(self, notification):
        self.owner.selection_changed()

    def control_textView_doCommandBySelector_(self, control, text_view, selector):
        # Esc in a cell editor arrives as cancelOperation:; unhandled, macOS just beeps.
        if str(selector) == "cancelOperation:":
            self.owner.cancel_editing()
            return True
        return False

    def addClicked_(self, sender):
        self.owner.add_tag()

    def copyClicked_(self, sender):
        self.owner.copy_selected()

    def deleteClicked_(self, sender):
        self.owner.delete_selected()

    def menuCopy_(self, sender):
        if self.owner.select_clicked_row():
            self.owner.copy_selected()

    def menuEdit_(self, sender):
        if self.owner.select_clicked_row():
            self.owner.edit_selected()

    def menuDelete_(self, sender):
        if self.owner.select_clicked_row():
            self.owner.delete_selected()


class CheatsheetWindow:
    """One reusable native window showing a `CheatsheetModel`."""

    def __init__(self, model: CheatsheetModel, *,
                 confirm: Callable[[str], bool] = _confirm_with_alert) -> None:
        self.model = model
        self.window = None
        self._confirm = confirm
        self.bridge = _Bridge.alloc().initWithOwner_(self)

    # --- public -------------------------------------------------------------

    def show(self) -> None:
        if self.window is None:
            self._build()
            self.window.center()
        self.model.reload()
        self._refresh()
        if self.model.rows:
            self._select(0)
        if not self._showing_error:
            self._set_status(_HINT)
        self.window.makeKeyAndOrderFront_(None)
        if NSApp() is not None:
            NSApp().activateIgnoringOtherApps_(True)   # accessory apps are never active by default

    def add_tag(self) -> None:
        index = self.model.start_draft()
        self._refresh()
        self._select(index)
        self.table.editColumn_row_withEvent_select_(0, index, None, True)
        self._set_status(_DRAFT_HINT)

    def cell_edited(self, row: int, column: str, value: str) -> None:
        was_draft = self.model.is_draft(row)
        error = self.model.edit(row, column, value)
        self._refresh()
        if error:
            self._set_status(error, is_error=True)
        elif self.model.is_draft(row):
            self._set_status(_DRAFT_HINT)
        elif was_draft:
            self._set_status(f"Added {self.model.rows[row].tag}")
        else:
            self._set_status(f"Saved {self.model.rows[row].tag}")

    def cancel_editing(self) -> None:
        """Esc: drop the typed text; an untouched new row disappears."""
        row = self.table.editedRow()
        self.table.abortEditing()
        self.window.makeFirstResponder_(self.table)
        if row >= 0 and self.model.is_draft(row) and self.model.rows[row] == Row("", "", ""):
            self.model.discard_draft()
            self._refresh()
            if self.model.rows:
                self._select(min(row, len(self.model.rows) - 1))
            self._set_status(_HINT)

    def selection_changed(self) -> None:
        """Drop an untouched new row once the user moves away from it."""
        rows = self.model.rows
        last = len(rows) - 1
        if (self.model.is_draft(last) and self.table.selectedRow() != last
                and rows[last] == Row("", "", "")):
            self.model.discard_draft()
            self._refresh()
            self._set_status(_HINT)

    def copy_selected(self) -> None:
        index = self.table.selectedRow()
        if index < 0 or self.model.is_draft(index):
            self._set_status("Select a decorator first.", is_error=True)
            return
        tag = self.model.copy_tag(index).strip()
        self._set_status(f"Copied {tag} - paste it into your prompt.")

    def edit_selected(self) -> None:
        index = self.table.selectedRow()
        if index >= 0:
            self.table.editColumn_row_withEvent_select_(0, index, None, True)

    def delete_selected(self) -> None:
        index = self.table.selectedRow()
        if index < 0:
            self._set_status("Select a decorator first.", is_error=True)
            return
        tag = self.model.rows[index].tag
        if not self.model.is_draft(index) and not self._confirm(f"Delete {tag}?"):
            return
        error = self.model.delete(index)
        self._refresh()
        if error:
            self._set_status(error, is_error=True)
        else:
            if self.model.rows:
                self._select(min(index, len(self.model.rows) - 1))
            self._set_status(f"Deleted {tag}" if tag else _HINT)

    def select_clicked_row(self) -> bool:
        row = self.table.clickedRow()
        if row < 0:
            return False
        self._select(row)
        return True

    def tooltip_for_row(self, row: int) -> str:
        return self.model.rows[row].instruction

    # --- building -----------------------------------------------------------

    def _build(self) -> None:
        style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
                 | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable)
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 720, 480), style, NSBackingStoreBuffered, False)
        win.setTitle_("Prompt Decorators")
        win.setReleasedWhenClosed_(False)
        win.setMinSize_((560, 300))
        content = win.contentView()

        table = _CheatsheetTable.alloc().initWithFrame_(NSMakeRect(0, 0, 680, 380))
        table.owner = self
        for ident, title, width in _COLUMNS:
            col = NSTableColumn.alloc().initWithIdentifier_(ident)
            col.headerCell().setStringValue_(title)
            col.setWidth_(width)
            col.setEditable_(True)
            col.dataCell().setLineBreakMode_(NSLineBreakByTruncatingTail)
            table.addTableColumn_(col)
        table.setDataSource_(self.bridge)
        table.setDelegate_(self.bridge)
        table.setUsesAlternatingRowBackgroundColors_(True)
        table.setMenu_(self._context_menu())

        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 80, 680, 380))
        scroll.setDocumentView_(table)
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(NSBezelBorder)
        scroll.setAutoresizingMask_(_WIDTH | _HEIGHT)
        content.addSubview_(scroll)

        self.add_button = self._button("+ Add Tag", NSMakeRect(20, 44, 120, 28), "addClicked:")
        self.add_button.setAutoresizingMask_(_TOP_MARGIN)
        content.addSubview_(self.add_button)
        for title, x, action in (("Delete…", 450, "deleteClicked:"), ("Copy Tag", 580, "copyClicked:")):
            button = self._button(title, NSMakeRect(x, 44, 120, 28), action)
            button.setAutoresizingMask_(_LEFT_MARGIN | _TOP_MARGIN)
            content.addSubview_(button)

        self.status_label = self._label("", NSMakeRect(20, 14, 680, 20))
        self.status_label.setAutoresizingMask_(_WIDTH | _TOP_MARGIN)
        content.addSubview_(self.status_label)

        self.window, self.table = win, table

    def _context_menu(self):
        menu = NSMenu.alloc().init()
        for title, action in (("Copy Tag", "menuCopy:"), ("Edit", "menuEdit:"), (None, None),
                              ("Delete…", "menuDelete:")):
            if title is None:
                menu.addItem_(NSMenuItem.separatorItem())
                continue
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, "")
            item.setTarget_(self.bridge)
            menu.addItem_(item)
        return menu

    def _button(self, title, frame, action):
        button = NSButton.alloc().initWithFrame_(frame)
        button.setTitle_(title)
        button.setBezelStyle_(1)  # rounded push button
        button.setTarget_(self.bridge)
        button.setAction_(action)
        return button

    def _label(self, text, frame):
        label = NSTextField.alloc().initWithFrame_(frame)
        label.setStringValue_(text)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(True)
        label.setAutoresizingMask_(_TOP_MARGIN)
        return label

    # --- state --------------------------------------------------------------

    def _select(self, row: int) -> None:
        self.table.selectRowIndexes_byExtendingSelection_(NSIndexSet.indexSetWithIndex_(row), False)
        self.table.scrollRowToVisible_(row)

    def _refresh(self) -> None:
        # An open cell editor would write its stale text back into the reloaded row.
        if self.table.editedRow() >= 0:
            self.table.abortEditing()
        self.table.reloadData()
        ok = self.model.error is None
        self.add_button.setEnabled_(ok)
        if not ok:
            self._set_status(self.model.error, is_error=True)
        elif self._showing_error:
            self._set_status("")

    _showing_error = False

    def _set_status(self, text: str, *, is_error: bool = False) -> None:
        self._showing_error = is_error
        self.status_label.setStringValue_(text)
        self.status_label.setTextColor_(
            NSColor.systemRedColor() if is_error else NSColor.secondaryLabelColor())
