"""Settings window in Qt: record the two global shortcuts and restore the default decorators."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from prompt_decorators.keymaps import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, WINDOWS, Keymap
from prompt_decorators.settings import Shortcut, shortcut_from_virtual_key
from prompt_decorators.settings_model import SettingsModel

ACTIONS = (("expand", "Expand tags:"), ("cheatsheet", "Show cheatsheet:"))
_ERROR_STYLE = "color: #c62828;"
_MODIFIER_KEYS = (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                  Qt.Key.Key_AltGr)
_MASKS = ((Qt.KeyboardModifier.ControlModifier, MOD_CONTROL), (Qt.KeyboardModifier.AltModifier, MOD_ALT),
          (Qt.KeyboardModifier.ShiftModifier, MOD_SHIFT), (Qt.KeyboardModifier.MetaModifier, MOD_WIN))


def qt_modifiers_to_mask(mods: Qt.KeyboardModifier) -> int:
    """Qt's modifier flags as a RegisterHotKey mask (Meta is the Windows key on Windows)."""
    return sum(mask for flag, mask in _MASKS if mods & flag)


def _confirm_restore() -> bool:
    box = QMessageBox(QMessageBox.Icon.Warning, "Prompt Decorators",
                      "Restore the default decorators?")
    box.setInformativeText(
        "All your decorators will be replaced with the built-in set, including any you "
        "added or edited. A backup of the current file is saved next to it first.")
    restore = box.addButton("Restore Defaults", QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is restore


class _Window(QWidget):
    """Sends every key press to the recorder while recording, and cancels it on close."""

    def __init__(self, owner: SettingsWindow) -> None:
        super().__init__()
        self._owner = owner

    def event(self, event):
        # Tab would otherwise move the focus before keyPressEvent sees it.
        if event.type() == QEvent.Type.KeyPress and self._owner.recording is not None:
            self._owner._key_pressed(event)
            return True
        return super().event(event)

    def closeEvent(self, event):   # noqa: N802  (Qt name)
        self._owner.cancel_recording()
        super().closeEvent(event)


class SettingsWindow:
    """One reusable settings window.

    While a shortcut is being recorded the global hotkeys are paused (`pause`/`resume`),
    so pressing the current combination records it instead of triggering it.
    """

    def __init__(self, model: SettingsModel, *, pause: Callable[[], None] = lambda: None,
                 resume: Callable[[], None] = lambda: None,
                 confirm_restore: Callable[[], bool] = _confirm_restore,
                 keymap: Keymap = WINDOWS) -> None:
        self.model = model
        self.window: QWidget | None = None
        self.recording: str | None = None
        self.keymap = keymap
        self._pause, self._resume = pause, resume
        self._confirm_restore = confirm_restore

    # --- public -------------------------------------------------------------

    def show(self) -> None:
        if self.window is None:
            self._build()
        self._refresh()
        self._set_status(self.model.error or "", is_error=self.model.error is not None)
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def start_recording(self, action: str) -> None:
        self.cancel_recording()
        self.recording = action
        self._pause()
        self.buttons[action].setText("Type a shortcut…")
        self._set_status("Press the new shortcut, or Esc to cancel.")
        self.window.grabKeyboard()   # a focused button would otherwise take Space and Enter

    def finish_recording(self, shortcut: Shortcut | None) -> None:
        """End recording with a new shortcut, or None to cancel."""
        action = self.recording
        if action is None:
            return
        self.window.releaseKeyboard()
        self.recording = None
        error = self.model.set_shortcut(action, shortcut) if shortcut is not None else None
        self._resume()
        self._refresh()
        if error:
            self._set_status(error, is_error=True)
        elif shortcut is None:
            self._set_status("")
        else:
            note = self.model.last_warning
            self._set_status(f"Saved: {shortcut.display(self.keymap)}" + (f" {note}" if note else ""))

    def cancel_recording(self) -> None:
        self.finish_recording(None)

    def reset_shortcuts(self) -> None:
        self.cancel_recording()
        error = self.model.reset_shortcuts()
        self._refresh()
        self._set_status(error or "Shortcuts reset to the defaults.", is_error=error is not None)

    def restore_decorators(self) -> None:
        self.cancel_recording()
        if not self._confirm_restore():
            return
        try:
            self._set_status(self.model.restore_decorators())
        except OSError as exc:
            self._set_status(f"Cannot restore the defaults: {exc}", is_error=True)

    # --- building -----------------------------------------------------------

    def _build(self) -> None:
        win = _Window(self)
        win.setWindowTitle("Prompt Decorators Settings")
        win.setMinimumWidth(460)

        layout = QVBoxLayout(win)
        layout.addWidget(self._heading("Keyboard Shortcuts"))
        grid = QGridLayout()
        self.buttons: dict[str, QPushButton] = {}
        for row, (action, caption) in enumerate(ACTIONS):
            grid.addWidget(QLabel(caption), row, 0)
            button = QPushButton("")
            button.setMinimumWidth(170)
            button.clicked.connect(lambda _=False, a=action: self.start_recording(a))
            grid.addWidget(button, row, 1)
            self.buttons[action] = button
        reset = QPushButton("Reset Shortcuts")
        reset.clicked.connect(self.reset_shortcuts)
        grid.addWidget(reset, len(ACTIONS), 1)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)

        layout.addSpacing(12)
        layout.addWidget(self._heading("Decorators"))
        self.restore_button = QPushButton("Restore Default Decorators…")
        self.restore_button.clicked.connect(self.restore_decorators)
        layout.addWidget(self.restore_button, 0, Qt.AlignmentFlag.AlignLeft)

        layout.addStretch(1)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status_label)
        self.window = win

    @staticmethod
    def _heading(text: str) -> QLabel:
        label = QLabel(text)
        font = QFont(label.font())
        font.setBold(True)
        label.setFont(font)
        return label

    # --- recording ----------------------------------------------------------

    def _key_pressed(self, event) -> None:
        if event.key() in _MODIFIER_KEYS:
            return                                   # wait for the actual key
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() == Qt.Key.Key_Escape and not mods:
            self.cancel_recording()
            return
        self.finish_recording(shortcut_from_virtual_key(
            int(event.nativeVirtualKey()), qt_modifiers_to_mask(mods)))

    # --- state --------------------------------------------------------------

    def _refresh(self) -> None:
        for action, _ in ACTIONS:
            self.buttons[action].setText(getattr(self.model.settings, action).display(self.keymap))

    def _set_status(self, text: str, *, is_error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet(_ERROR_STYLE if is_error else "")
