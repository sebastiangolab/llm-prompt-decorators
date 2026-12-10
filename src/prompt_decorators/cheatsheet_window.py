"""Cheatsheet: list of decorators with one-click copy, plus a form for adding new ones."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import objc
from AppKit import (
    NSApp,
    NSBackingStoreBuffered,
    NSBezelBorder,
    NSButton,
    NSColor,
    NSFont,
    NSLineBreakByTruncatingTail,
    NSMakeRect,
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


# Autoresizing: the table grows with the window; the form stays glued to the bottom.
_WIDTH, _HEIGHT = NSViewWidthSizable, NSViewHeightSizable
_TOP_MARGIN, _LEFT_MARGIN = NSViewMaxYMargin, NSViewMinXMargin
_COLUMNS = (("tag", "Tag", 110), ("description", "Description", 200), ("instruction", "Instruction", 360))


class _Bridge(NSObject):
    """Objective-C side of the window: table data source/delegate and button targets."""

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

    def tableView_toolTipForCell_rect_tableColumn_row_mouseLocation_(
            self, table, cell, rect, column, row, location):
        return self.owner.tooltip_for_row(row), rect

    def addClicked_(self, sender):
        self.owner.submit()

    def copyClicked_(self, sender):
        self.owner.copy_selected()


class CheatsheetWindow:
    """One reusable native window showing a `CheatsheetModel`."""

    def __init__(self, model: CheatsheetModel) -> None:
        self.model = model
        self.window = None
        self._bridge = _Bridge.alloc().initWithOwner_(self)

    # --- public -------------------------------------------------------------

    def show(self) -> None:
        if self.window is None:
            self._build()
            self.window.center()
        self.model.reload()
        self._refresh()
        self.window.makeKeyAndOrderFront_(None)
        if NSApp() is not None:
            NSApp().activateIgnoringOtherApps_(True)   # accessory apps are never active by default

    def submit(self) -> None:
        error = self.model.add(str(self.name_field.stringValue()),
                               str(self.description_field.stringValue()),
                               str(self.instruction_field.stringValue()))
        self._refresh()
        if error:
            self._set_status(error, is_error=True)
            return
        for field in (self.name_field, self.description_field, self.instruction_field):
            field.setStringValue_("")
        self._set_status(f"Added {self.model.rows[-1].tag}")

    def copy_selected(self) -> None:
        index = self.table.selectedRow()
        if index < 0:
            self._set_status("Select a decorator first.", is_error=True)
            return
        tag = self.model.copy_tag(index).strip()
        self._set_status(f"Copied {tag} - paste it into your prompt.")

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
        win.setMinSize_((560, 360))
        content = win.contentView()

        table = NSTableView.alloc().initWithFrame_(NSMakeRect(0, 0, 680, 290))
        for ident, title, width in _COLUMNS:
            col = NSTableColumn.alloc().initWithIdentifier_(ident)
            col.headerCell().setStringValue_(title)
            col.setWidth_(width)
            col.setEditable_(False)
            col.dataCell().setLineBreakMode_(NSLineBreakByTruncatingTail)
            table.addTableColumn_(col)
        table.setDataSource_(self._bridge)
        table.setDelegate_(self._bridge)
        table.setTarget_(self._bridge)
        table.setDoubleAction_("copyClicked:")
        table.setUsesAlternatingRowBackgroundColors_(True)

        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 170, 680, 290))
        scroll.setDocumentView_(table)
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(NSBezelBorder)
        scroll.setAutoresizingMask_(_WIDTH | _HEIGHT)
        content.addSubview_(scroll)

        copy_button = self._button("Copy Tag", NSMakeRect(580, 136, 120, 28), "copyClicked:")
        copy_button.setAutoresizingMask_(_LEFT_MARGIN | _TOP_MARGIN)
        content.addSubview_(copy_button)

        heading = self._label("Add a decorator (double-click a row to copy its tag)", NSMakeRect(20, 140, 540, 20))
        heading.setFont_(NSFont.boldSystemFontOfSize_(13))
        content.addSubview_(heading)

        self.name_field = self._field(content, "Name:", 108, 160)
        self.description_field = self._field(content, "Description:", 78, 460)
        self.instruction_field = self._field(content, "Instruction:", 48, 460)

        self.add_button = self._button("Add", NSMakeRect(600, 44, 100, 28), "addClicked:")
        self.add_button.setAutoresizingMask_(_LEFT_MARGIN | _TOP_MARGIN)
        content.addSubview_(self.add_button)

        self.status_label = self._label("", NSMakeRect(20, 14, 680, 20))
        self.status_label.setAutoresizingMask_(_WIDTH | _TOP_MARGIN)
        content.addSubview_(self.status_label)

        self.window, self.table = win, table

    def _button(self, title, frame, action):
        button = NSButton.alloc().initWithFrame_(frame)
        button.setTitle_(title)
        button.setBezelStyle_(1)  # rounded push button
        button.setTarget_(self._bridge)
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

    def _field(self, content, caption, y, width):
        content.addSubview_(self._label(caption, NSMakeRect(20, y + 2, 90, 20)))
        field = NSTextField.alloc().initWithFrame_(NSMakeRect(120, y, width, 24))
        field.setAutoresizingMask_(_TOP_MARGIN | (_WIDTH if width > 200 else 0))
        content.addSubview_(field)
        return field

    # --- state --------------------------------------------------------------

    def _refresh(self) -> None:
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
