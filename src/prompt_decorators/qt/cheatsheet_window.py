"""The cheatsheet window in Qt: the same behaviour as the macOS one, Windows keys."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QItemSelectionModel, QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyledItemDelegate,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from prompt_decorators.cheatsheet_model import CheatsheetModel, Row

_COLUMNS = (("tag", "Tag", 110), ("description", "Description", 200), ("instruction", "Instruction", 360))
_HINT = "Double-click a cell or press F2 to edit it. Ctrl+C copies the selected tag, Delete removes it."
_DRAFT_HINT = "Fill in the tag name and instruction; the new tag is saved once both are set."
_ERROR_STYLE = "color: #c62828;"
_EDITABLE = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable


def _confirm_with_dialog(question: str) -> bool:
    box = QMessageBox(QMessageBox.Icon.Warning, "Prompt Decorators", question)
    box.setInformativeText("This cannot be undone.")
    delete = box.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is delete


class _Rows(QAbstractTableModel):
    """Shows the CheatsheetModel's rows; edits go back to the window."""

    def __init__(self, owner: CheatsheetWindow) -> None:
        super().__init__()
        self._owner = owner

    def rowCount(self, parent=QModelIndex()):   # noqa: N802  (Qt names)
        return 0 if parent.isValid() else len(self._owner.model.rows)

    def columnCount(self, parent=QModelIndex()):   # noqa: N802
        return 0 if parent.isValid() else len(_COLUMNS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        rows = self._owner.model.rows
        if not index.isValid() or index.row() >= len(rows):
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return getattr(rows[index.row()], _COLUMNS[index.column()][0])
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._owner.tooltip_for_row(index.row()) or None
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):   # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return _COLUMNS[section][1]
        return None

    def flags(self, index):
        return _EDITABLE if index.isValid() else Qt.ItemFlag.NoItemFlags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):   # noqa: N802
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        self._owner.cell_edited(index.row(), _COLUMNS[index.column()][0], str(value))
        return True

    def reload(self) -> None:
        self.beginResetModel()
        self.endResetModel()


class _Table(QTableView):
    """Ctrl+C copies the selected tag, Delete deletes it, F2 edits on every system."""

    def __init__(self, owner: CheatsheetWindow) -> None:
        super().__init__()
        self._owner = owner

    def keyPressEvent(self, event):   # noqa: N802
        if self.state() != QAbstractItemView.State.EditingState:
            if event.matches(QKeySequence.StandardKey.Copy):
                self._owner.copy_selected()
                return
            if event.key() == Qt.Key.Key_Delete and not event.modifiers():
                self._owner.delete_selected()
                return
            if event.key() == Qt.Key.Key_F2 and self.currentIndex().isValid():
                self.edit(self.currentIndex())   # Qt binds F2 only outside macOS
                return
        super().keyPressEvent(event)


class CheatsheetWindow:
    """One reusable window showing a `CheatsheetModel`."""

    def __init__(self, model: CheatsheetModel, *,
                 confirm: Callable[[str], bool] = _confirm_with_dialog) -> None:
        self.model = model
        self.window: QWidget | None = None
        self._confirm = confirm
        self._showing_error = False
        self._edited_row = -1
        self._refreshing = False

    # --- public -------------------------------------------------------------

    def show(self) -> None:
        if self.window is None:
            self._build()
        self.model.reload()
        self._refresh()
        if self.model.rows:
            self._select(0)
        if not self._showing_error:
            self._set_status(_HINT)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def add_tag(self) -> None:
        index = self.model.start_draft()
        self._refresh()
        self._select(index)
        self.table.edit(self._rows.index(index, 0))
        self._set_status(_DRAFT_HINT)

    def cell_edited(self, row: int, column: str, value: str) -> None:
        was_draft = self.model.is_draft(row)
        error = self.model.edit(row, column, value)
        self._refresh()
        if self.model.rows and row < len(self.model.rows):
            self._select(row)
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
        row, self._edited_row = self._edited_row, -1
        if row >= 0:
            editor = self.table.indexWidget(self._rows.index(row, self.table.currentIndex().column()))
            if editor is not None:   # still open (called directly, not from Esc)
                self.table.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)
        self.table.setFocus()
        if row >= 0 and self.model.is_draft(row) and self.model.rows[row] == Row("", "", ""):
            self.model.discard_draft()
            self._refresh()
            if self.model.rows:
                self._select(min(row, len(self.model.rows) - 1))
            self._set_status(_HINT)

    def selection_changed(self) -> None:
        """Drop an untouched new row once the user moves away from it."""
        if self._refreshing:
            return
        rows = self.model.rows
        last = len(rows) - 1
        if (self.model.is_draft(last) and self._selected_row() != last
                and rows[last] == Row("", "", "")):
            selected = self._selected_row()
            self.model.discard_draft()
            self._refresh()
            if 0 <= selected < len(self.model.rows):
                self._select(selected)
            self._set_status(_HINT)

    def copy_selected(self) -> None:
        index = self._selected_row()
        if index < 0 or self.model.is_draft(index):
            self._set_status("Select a decorator first.", is_error=True)
            return
        tag = self.model.copy_tag(index).strip()
        self._set_status(f"Copied {tag} - paste it into your prompt.")

    def delete_selected(self) -> None:
        index = self._selected_row()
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

    def tooltip_for_row(self, row: int) -> str:
        return self.model.rows[row].instruction

    # --- building -----------------------------------------------------------

    def _build(self) -> None:
        win = QWidget()
        win.setWindowTitle("Prompt Decorators")
        win.resize(720, 480)
        win.setMinimumSize(560, 300)

        self._rows = _Rows(self)
        table = _Table(self)
        table.setModel(self._rows)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                              | QAbstractItemView.EditTrigger.EditKeyPressed)
        table.setAlternatingRowColors(True)
        table.setWordWrap(False)
        table.verticalHeader().hide()
        for column, (_, _, width) in enumerate(_COLUMNS):
            table.setColumnWidth(column, width)
        table.horizontalHeader().setSectionResizeMode(len(_COLUMNS) - 1, QHeaderView.ResizeMode.Stretch)
        delegate = _Delegate(self, table)
        table.setItemDelegate(delegate)
        delegate.closeEditor.connect(self._editor_closed)   # after the view's own handler
        table.selectionModel().selectionChanged.connect(lambda *_: self.selection_changed())
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(self._show_context_menu)

        self.add_button = QPushButton("+ Add Tag")
        self.add_button.clicked.connect(self.add_tag)
        delete_button = QPushButton("Delete…")
        delete_button.clicked.connect(self.delete_selected)
        copy_button = QPushButton("Copy Tag")
        copy_button.clicked.connect(self.copy_selected)
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addStretch(1)
        buttons.addWidget(delete_button)
        buttons.addWidget(copy_button)

        self.status_label = QLabel("")
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        layout = QVBoxLayout(win)
        layout.addWidget(table, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.status_label)

        self.window, self.table = win, table

    def _context_menu(self, row: int) -> QMenu:
        """The right-click menu for `row`, which becomes the selected row."""
        self._select(row)
        menu = QMenu(self.table)
        menu.addAction("Copy Tag", self.copy_selected)
        menu.addSeparator()
        menu.addAction("Delete…", self.delete_selected)
        return menu

    def _show_context_menu(self, pos: QPoint) -> None:
        row = self.table.indexAt(pos).row()
        if row >= 0:
            self._context_menu(row).exec(self.table.viewport().mapToGlobal(pos))

    # --- state --------------------------------------------------------------

    def _editor_closed(self, editor, hint) -> None:
        if hint == QAbstractItemDelegate.EndEditHint.RevertModelCache:
            self.cancel_editing()
        else:
            self._edited_row = -1

    def _selected_row(self) -> int:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def _select(self, row: int) -> None:
        index = self._rows.index(row, 0)
        self.table.selectionModel().setCurrentIndex(
            index, QItemSelectionModel.SelectionFlag.ClearAndSelect
            | QItemSelectionModel.SelectionFlag.Rows)
        self.table.scrollTo(index)

    def _refresh(self) -> None:
        self._refreshing = True
        try:
            self._rows.reload()   # also closes an open cell editor without saving it
        finally:
            self._refreshing = False
        ok = self.model.error is None
        self.add_button.setEnabled(ok)
        if not ok:
            self._set_status(self.model.error, is_error=True)
        elif self._showing_error:
            self._set_status("")

    def _set_status(self, text: str, *, is_error: bool = False) -> None:
        self._showing_error = is_error
        self.status_label.setText(text)
        self.status_label.setStyleSheet(_ERROR_STYLE if is_error else "")


class _Delegate(QStyledItemDelegate):
    """Remembers which row is being edited, so Esc can drop an untouched new row."""

    def __init__(self, owner: CheatsheetWindow, parent) -> None:
        super().__init__(parent)
        self._owner = owner

    def createEditor(self, parent, option, index):   # noqa: N802
        self._owner._edited_row = index.row()
        return super().createEditor(parent, option, index)
