"""The Windows app: a notification-area (tray) icon, global hotkeys and the Qt windows.

Windows-only modules are imported where they are first needed, so the app can be tested
with fakes on any system.
"""

from __future__ import annotations

import importlib
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon, QImage
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from prompt_decorators.cheatsheet_model import CheatsheetModel
from prompt_decorators.config import USER_FILE_NAME, ensure_user_file, load_config
from prompt_decorators.expander import Expander
from prompt_decorators.hotkey_gate import ExpandGate, HotkeyUnavailable
from prompt_decorators.keymaps import MOD_ALT, MOD_WIN, WINDOWS
from prompt_decorators.qt.cheatsheet_window import CheatsheetWindow
from prompt_decorators.qt.settings_window import SettingsWindow
from prompt_decorators.settings import SETTINGS_FILE_NAME, Settings, load_settings
from prompt_decorators.settings_model import SettingsModel

TITLE = "Prompt Decorators"
_ICON = Path(__file__).resolve().parents[1] / "assets" / "app.ico"
_ALREADY_RUNNING_TEXT = ("Look for its speech bubble icon in the notification area. To start this "
                         "copy instead, quit the running one first (tray icon → Quit Prompt Decorators).")


class _QtTextSink:
    """A normal copy (kept in clipboard history), used when the user copies a tag."""

    def set_text(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)


def _beep() -> None:
    import winsound

    winsound.MessageBeep()


def check_app_icon() -> None:
    """The tray icon file loads (catches a missing file or a missing Qt image plugin)."""
    if QImage(str(_ICON)).isNull():
        raise RuntimeError(f"Cannot load the app icon {_ICON}")


def _app_icon() -> QIcon:
    if _ICON.exists():
        return QIcon(str(_ICON))
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation)


class TrayApp:
    def __init__(self, user_dir: Path, *, register: Callable[..., object] | None = None,
                 clipboard=None, own_app_is_active: Callable[[], bool] | None = None,
                 frontmost_app: Callable[[], str | None] | None = None, keyboard=None,
                 beep: Callable[[], None] | None = None,
                 notify: Callable[[str], None] | None = None,
                 sleep: Callable[[float], None] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        from prompt_decorators.windows import foreground

        self.user_dir = user_dir
        self.message_window = None
        self._register_fn = register
        self._clipboard = clipboard
        self._keyboard = keyboard
        self._beep = beep or _beep
        self._sleep_fn = sleep
        self._notify = notify or self._show_balloon
        self.gate = ExpandGate(
            own_app_is_active=own_app_is_active or foreground.own_window_is_active,
            frontmost_app=frontmost_app or foreground.foreground_exe,
            terminals=foreground.TERMINAL_EXE_NAMES,
            is_trusted=lambda: True, request_trust=lambda: None,   # no permission on Windows
            clock=clock)
        self.tray_icon: QSystemTrayIcon | None = None
        self._cheatsheet: CheatsheetWindow | None = None
        self._settings_window: SettingsWindow | None = None
        self._hotkeys: list[object] = []   # keep registrations alive
        self._settings: Settings | None = None
        self._expander: Expander | None = None
        self.menu = self._build_menu()

    # --- Windows pieces, created on first use ------------------------------------

    def _window(self):
        if self.message_window is None:
            from prompt_decorators.windows.message_window import MessageWindow

            self.message_window = MessageWindow()
        return self.message_window

    def _register(self, callback: Callable[[], None], *, virtual_key: int, modifiers: int):
        if self._register_fn is None:
            from prompt_decorators.windows.hotkeys import Hotkeys

            self._register_fn = Hotkeys(self._window()).register
        return self._register_fn(callback, virtual_key=virtual_key, modifiers=modifiers)

    def _get_clipboard(self):
        if self._clipboard is None:
            from prompt_decorators.windows.clipboard import WinClipboard

            from prompt_decorators.windows.message_window import pumping_sleep

            self._clipboard = WinClipboard(self._window().hwnd, sleep=pumping_sleep)
        return self._clipboard

    def _sleep(self, seconds: float) -> None:
        """Waits during an expansion keep answering other apps' messages (see pumping_sleep)."""
        if self._sleep_fn is None:
            from prompt_decorators.windows.message_window import pumping_sleep

            self._sleep_fn = pumping_sleep
        self._sleep_fn(seconds)

    def _get_keyboard(self):
        if self._keyboard is None:
            from prompt_decorators.windows.keyboard import WinKeyboard
            from prompt_decorators.windows.message_window import pumping_sleep

            self._keyboard = WinKeyboard(sleep=pumping_sleep)
        return self._keyboard

    # --- menu ------------------------------------------------------------------

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        self._show_action = menu.addAction("Show Cheatsheet", self.show_cheatsheet)
        menu.addAction("Open decorators.json", self.open_user_file)
        menu.addSeparator()
        menu.addAction("Settings…", self.show_settings)
        menu.addSeparator()
        menu.addAction("Quit Prompt Decorators", QApplication.quit)
        return menu

    def menu_titles(self) -> list[str]:
        return [a.text().split("\t")[0] for a in self.menu.actions() if not a.isSeparator()]

    def _create_tray_icon(self) -> None:
        if self.tray_icon is not None:
            return
        icon = QSystemTrayIcon(_app_icon())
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

    # --- actions ---------------------------------------------------------------

    def user_file(self) -> Path:
        return ensure_user_file(self.user_dir)

    def show_cheatsheet(self) -> None:
        if self._cheatsheet is None:
            self._cheatsheet = CheatsheetWindow(CheatsheetModel(self.user_file(), _QtTextSink()))
        self._cheatsheet.show()

    def show_settings(self) -> None:
        if self._settings_window is None:
            model = SettingsModel(self.user_dir / SETTINGS_FILE_NAME, self.user_file(),
                                  apply=self.apply_settings, on_restored=self._decorators_restored,
                                  keymap=WINDOWS)
            self._settings_window = SettingsWindow(model, pause=self.pause_hotkeys,
                                                   resume=self._resume_and_report, keymap=WINDOWS)
        self._settings_window.show()

    def _decorators_restored(self) -> None:
        if self._cheatsheet is not None and self._cheatsheet.window is not None \
                and self._cheatsheet.window.isVisible():
            self._cheatsheet.show()

    def open_user_file(self) -> None:
        subprocess.Popen(["notepad.exe", str(self.user_file())])

    def start(self) -> None:
        first_run = not (self.user_dir / USER_FILE_NAME).exists()
        self.user_file()
        self._create_tray_icon()
        self._expander = Expander(self._get_clipboard(), self._get_keyboard(),
                                  lambda: load_config(self.user_file()), sleep=self._sleep)
        settings, error = load_settings(self.user_dir / SETTINGS_FILE_NAME, WINDOWS)
        if error:
            print(error, file=sys.stderr)
        self._use_settings(settings)
        self.pause_hotkeys()
        for message in self._register_all():
            self._notify(f"{message[:-1]}. Choose another shortcut in Settings.")
        if first_run:
            self._notify(f"Prompt Decorators is running in the notification area. "
                         f"{settings.expand.display(WINDOWS)} expands tags, "
                         f"{settings.cheatsheet.display(WINDOWS)} shows the cheatsheet.")

    def stop(self) -> None:
        self.pause_hotkeys()
        if self.tray_icon is not None:
            self.tray_icon.hide()   # otherwise a dead icon stays until the mouse passes over it
        if self.message_window is not None:
            self.message_window.destroy()

    # --- hotkeys ---------------------------------------------------------------

    def apply_settings(self, settings: Settings) -> None:
        """(Re-)register both hotkeys; raises HotkeyUnavailable if one cannot be registered."""
        self._use_settings(settings)
        self.pause_hotkeys()
        self.resume_hotkeys()

    def _use_settings(self, settings: Settings) -> None:
        self._settings = settings
        self._show_action.setText(f"Show Cheatsheet\t{settings.cheatsheet.display(WINDOWS)}")

    def pause_hotkeys(self) -> None:
        for registration in self._hotkeys:
            registration.unregister()
        self._hotkeys.clear()

    def resume_hotkeys(self) -> None:
        """Register every shortcut that is free, then report all taken ones in one error."""
        failed = self._register_all()
        if failed:
            raise HotkeyUnavailable(" ".join(failed))

    def _resume_and_report(self) -> None:
        try:
            self.resume_hotkeys()
        except HotkeyUnavailable as exc:
            self._notify(str(exc))

    def _register_all(self) -> list[str]:
        if self._settings is None or self._hotkeys:
            return []
        failed = []
        for callback, shortcut in ((self.on_expand, self._settings.expand),
                                   (self.show_cheatsheet, self._settings.cheatsheet)):
            try:
                self._hotkeys.append(self._register(
                    callback, virtual_key=shortcut.key_code, modifiers=shortcut.modifiers))
            except HotkeyUnavailable as exc:
                failed.append(str(exc))
        return failed

    def on_expand(self) -> None:
        if self._settings is not None and self._settings.expand.modifiers & (MOD_ALT | MOD_WIN):
            # Released alone, Alt opens the app's menu bar and Win the Start menu.
            self._get_keyboard().mask_modifier_release()
        try:
            self.gate.on_hotkey(self._expander, self._beep)
        except OSError as exc:   # e.g. another app kept the clipboard open
            print(exc, file=sys.stderr)
            self._beep()


class _NoRegistration:
    def unregister(self) -> None:
        pass


def show_already_running() -> None:
    """Tell the user a second copy will not start (the first one keeps running)."""
    from prompt_decorators.windows import win32

    print("Prompt Decorators is already running; not starting a second copy.", file=sys.stderr)
    win32.MessageBoxW(None, _ALREADY_RUNNING_TEXT, "Prompt Decorators is already running",
                      win32.MB_OK | win32.MB_ICONINFORMATION)


def check(user_dir: Path, path: Path) -> str:
    """Build the tray menu and the cheatsheet without showing them (smoke test for packaged builds)."""
    for name in ("win32", "message_window", "hotkeys", "clipboard", "keyboard", "foreground"):
        importlib.import_module(f"prompt_decorators.windows.{name}")   # all bundled?
    QApplication.instance() or QApplication(sys.argv[:1])
    check_app_icon()
    TrayApp(user_dir, register=lambda *a, **k: _NoRegistration()).menu_titles()
    CheatsheetWindow(CheatsheetModel(path, _QtTextSink()))._build()
    return "tray menu and cheatsheet built"


def run_app(user_dir: Path) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)   # closing the cheatsheet must not quit the app
    app.setApplicationName(TITLE)
    app.setWindowIcon(_app_icon())
    tray = TrayApp(user_dir)
    tray.start()
    print("Prompt Decorators is running in the notification area.", file=sys.stderr)
    try:
        return app.exec()
    finally:
        tray.stop()
