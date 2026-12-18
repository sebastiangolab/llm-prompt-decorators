"""The Windows app: a notification-area (tray) icon, the global hotkeys and the Qt windows.

TrayApp receives every Windows piece (hotkeys, clipboard, keyboard, sound) from its caller,
so the tests run it with fakes on any system; `_create_app` wires up the real ones.
"""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from PySide6.QtGui import QGuiApplication, QIcon, QImage
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from prompt_decorators.cheatsheet_model import CheatsheetModel
from prompt_decorators.config import USER_FILE_NAME, ensure_user_file, load_config
from prompt_decorators.expander import Clipboard, Expander, Keyboard
from prompt_decorators.hotkey_gate import ExpandGate, HotkeyUnavailable
from prompt_decorators.keymaps import MOD_ALT, MOD_WIN, WINDOWS
from prompt_decorators.qt.cheatsheet_window import CheatsheetWindow
from prompt_decorators.qt.settings_window import SettingsWindow
from prompt_decorators.settings import SETTINGS_FILE_NAME, Settings, Shortcut, load_settings
from prompt_decorators.settings_model import SettingsModel
from prompt_decorators.windows.foreground import TERMINAL_EXE_NAMES

if TYPE_CHECKING:
    from prompt_decorators.windows.message_window import MessageWindow

TITLE = "Prompt Decorators"
_ICON = Path(__file__).resolve().parents[1] / "assets" / "app.ico"
_ALREADY_RUNNING_TEXT = ("Look for its speech bubble icon in the notification area. To start this "
                         "copy instead, quit the running one first (tray icon → Quit Prompt Decorators).")


class Registration(Protocol):
    def unregister(self) -> None: ...


class MaskingKeyboard(Keyboard, Protocol):
    def mask_modifier_release(self) -> None: ...


class _QtTextSink:
    """A normal copy (kept in clipboard history), used when the user copies a tag."""

    def set_text(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)


def check_app_icon() -> None:
    """The tray icon file loads (catches a missing file or a missing Qt image plugin)."""
    if QImage(str(_ICON)).isNull():
        raise RuntimeError(f"Cannot load the app icon {_ICON}")


class TrayApp:
    def __init__(self, user_dir: Path, *, register: Callable[..., Registration],
                 clipboard: Clipboard, keyboard: MaskingKeyboard,
                 own_app_is_active: Callable[[], bool], frontmost_app: Callable[[], str | None],
                 beep: Callable[[], None], sleep: Callable[[float], None],
                 notify: Callable[[str], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.user_dir = user_dir
        self._register = register
        self._keyboard = keyboard
        self._beep = beep
        self._notify = notify or self._show_balloon
        self._expander = Expander(clipboard, keyboard, lambda: load_config(self.user_file()),
                                  sleep=sleep)
        self.gate = ExpandGate(own_app_is_active=own_app_is_active, frontmost_app=frontmost_app,
                               terminals=TERMINAL_EXE_NAMES,
                               is_trusted=lambda: True, request_trust=lambda: None,  # no permission on Windows
                               clock=clock)
        self.tray_icon: QSystemTrayIcon | None = None
        self.cheatsheet: CheatsheetWindow | None = None
        self.settings_window: SettingsWindow | None = None
        self._hotkeys: list[Registration] = []   # keep registrations alive
        self._settings: Settings | None = None
        self.menu = self._build_menu()

    # --- tray icon and menu ------------------------------------------------------

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        self.show_action = menu.addAction("Show Cheatsheet", self.show_cheatsheet)
        menu.addAction("Open decorators.json", self.open_user_file)
        menu.addSeparator()
        menu.addAction("Settings…", self.show_settings)
        menu.addSeparator()
        menu.addAction("Quit Prompt Decorators", QApplication.quit)
        return menu

    def menu_titles(self) -> list[str]:
        return [a.text().split("\t")[0] for a in self.menu.actions() if not a.isSeparator()]

    def _create_tray_icon(self) -> None:
        icon = QSystemTrayIcon(QIcon(str(_ICON)))
        icon.setToolTip(TITLE)
        icon.setContextMenu(self.menu)
        icon.activated.connect(self._icon_activated)
        icon.show()
        self.tray_icon = icon

    def _icon_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:   # left click
            self.show_cheatsheet()

    def _show_balloon(self, text: str) -> None:
        if self.tray_icon is not None:
            self.tray_icon.showMessage(TITLE, text)

    # --- actions -----------------------------------------------------------------

    def user_file(self) -> Path:
        return ensure_user_file(self.user_dir)

    def show_cheatsheet(self) -> None:
        if self.cheatsheet is None:
            self.cheatsheet = CheatsheetWindow(CheatsheetModel(self.user_file(), _QtTextSink()))
        self.cheatsheet.show()

    def show_settings(self) -> None:
        if self.settings_window is None:
            model = SettingsModel(self.user_dir / SETTINGS_FILE_NAME, self.user_file(),
                                  apply=self.apply_settings, on_restored=self._decorators_restored,
                                  keymap=WINDOWS)
            self.settings_window = SettingsWindow(model, pause=self.pause_hotkeys,
                                                  resume=self._resume_and_report)
        self.settings_window.show()

    def _decorators_restored(self) -> None:
        if self.cheatsheet is not None and self.cheatsheet.window is not None \
                and self.cheatsheet.window.isVisible():
            self.cheatsheet.show()

    def open_user_file(self) -> None:
        subprocess.Popen(["notepad.exe", str(self.user_file())])

    def start(self) -> None:
        first_run = not (self.user_dir / USER_FILE_NAME).exists()
        self.user_file()
        self._create_tray_icon()
        settings, error = load_settings(self.user_dir / SETTINGS_FILE_NAME, WINDOWS)
        if error:
            print(error, file=sys.stderr)
        self._use_settings(settings)
        messages = [error] if error else []
        messages += [f"{taken} Choose another shortcut in Settings." for taken in self._register_all()]
        if first_run:
            messages.append(f"Prompt Decorators is running in the notification area. "
                            f"{settings.expand.display(WINDOWS)} expands tags, "
                            f"{settings.cheatsheet.display(WINDOWS)} shows the cheatsheet.")
        if messages:
            self._notify("\n".join(messages))   # one notice: a second one would hide the first

    def stop(self) -> None:
        self.pause_hotkeys()
        if self.tray_icon is not None:
            self.tray_icon.hide()   # otherwise a dead icon stays until the mouse passes over it

    # --- hotkeys -----------------------------------------------------------------

    def apply_settings(self, settings: Settings) -> None:
        """(Re-)register both hotkeys; raises HotkeyUnavailable if one cannot be registered."""
        self._use_settings(settings)
        self.pause_hotkeys()
        self.resume_hotkeys()

    def _use_settings(self, settings: Settings) -> None:
        self._settings = settings
        self.show_action.setText(f"Show Cheatsheet\t{settings.cheatsheet.display(WINDOWS)}")

    def pause_hotkeys(self) -> None:
        for registration in self._hotkeys:
            registration.unregister()
        self._hotkeys.clear()

    def resume_hotkeys(self) -> None:
        """Register every shortcut that is free, then report all taken ones in one error."""
        taken = self._register_all()
        if taken:
            raise HotkeyUnavailable(" ".join(taken))

    def _resume_and_report(self) -> None:
        try:
            self.resume_hotkeys()
        except HotkeyUnavailable as exc:
            self._notify(str(exc))

    def _register_all(self) -> list[str]:
        """Register the shortcuts that are free; return a message for each taken one."""
        if self._settings is None or self._hotkeys:
            return []
        taken = []
        for callback, shortcut in ((self.on_expand, self._settings.expand),
                                   (self.show_cheatsheet, self._settings.cheatsheet)):
            try:
                self._hotkeys.append(self._register(self._masked(callback, shortcut),
                                                    virtual_key=shortcut.key_code,
                                                    modifiers=shortcut.modifiers))
            except HotkeyUnavailable as exc:
                taken.append(str(exc))
        return taken

    def _masked(self, callback: Callable[[], None], shortcut: Shortcut) -> Callable[[], None]:
        """Released on its own, Alt opens the focused app's menu and Win the Start menu."""
        if not shortcut.modifiers & (MOD_ALT | MOD_WIN):
            return callback

        def masked() -> None:
            self._keyboard.mask_modifier_release()
            callback()
        return masked

    def on_expand(self) -> None:
        try:
            self.gate.on_hotkey(self._expander, self._beep)
        except OSError as exc:   # e.g. another app kept the clipboard open
            print(exc, file=sys.stderr)
            self._beep()


def _create_app(user_dir: Path) -> tuple[TrayApp, MessageWindow]:
    """The tray app wired to the real Windows pieces, and the window they share.

    Imported here, not at the top: these modules load user32.dll, which exists only on Windows.
    """
    import winsound

    from prompt_decorators.windows import foreground
    from prompt_decorators.windows.clipboard import WinClipboard
    from prompt_decorators.windows.hotkeys import Hotkeys
    from prompt_decorators.windows.keyboard import WinKeyboard
    from prompt_decorators.windows.message_window import MessageWindow, pumping_sleep

    window = MessageWindow()   # receives WM_HOTKEY and owns our clipboard writes
    tray = TrayApp(user_dir, register=Hotkeys(window).register,
                   clipboard=WinClipboard(window.hwnd, sleep=pumping_sleep),
                   keyboard=WinKeyboard(sleep=pumping_sleep),
                   own_app_is_active=foreground.own_window_is_active,
                   frontmost_app=foreground.foreground_exe,
                   beep=winsound.MessageBeep, sleep=pumping_sleep)
    return tray, window


def show_already_running() -> None:
    """Tell the user a second copy will not start (the first one keeps running)."""
    from prompt_decorators.windows import win32

    print("Prompt Decorators is already running; not starting a second copy.", file=sys.stderr)
    win32.MessageBoxW(None, _ALREADY_RUNNING_TEXT, "Prompt Decorators is already running",
                      win32.MB_OK | win32.MB_ICONINFORMATION)


def check(user_dir: Path, path: Path) -> str:
    """Build the app's objects without showing them (smoke test for packaged builds)."""
    QApplication.instance() or QApplication(sys.argv[:1])
    check_app_icon()
    tray, window = _create_app(user_dir)
    try:
        tray.menu_titles()
        CheatsheetWindow(CheatsheetModel(path, _QtTextSink()))._build()
    finally:
        window.destroy()
    return "tray menu and cheatsheet built"


def run_app(user_dir: Path) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)   # closing the cheatsheet must not quit the app
    app.setApplicationName(TITLE)
    app.setWindowIcon(QIcon(str(_ICON)))
    tray, window = _create_app(user_dir)
    tray.start()
    print("Prompt Decorators is running in the notification area.", file=sys.stderr)
    try:
        return app.exec()
    finally:
        tray.stop()
        window.destroy()
