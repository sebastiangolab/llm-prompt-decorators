"""The tray app with fake Windows pieces (CI runs it on Windows; it also runs elsewhere)."""

import sys
from dataclasses import replace

import pytest
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import MOD_ALT, MOD_CONTROL, WINDOWS
from prompt_decorators.settings import Shortcut, default_settings, save_settings, shortcut_from_virtual_key
from prompt_decorators.windows import tray as tray_module
from prompt_decorators.windows.clipboard import ClipboardBusy
from prompt_decorators.windows.tray import TrayApp

FIRST_RUN = ("Prompt Decorators is running in the notification area. Ctrl+Shift+E expands tags, "
             "Ctrl+Shift+D shows the cheatsheet.")


@pytest.fixture(scope="module", autouse=True)
def app():
    qt = QApplication.instance() or QApplication([])
    qt.setQuitOnLastWindowClosed(False)
    return qt


class FakeRegistration:
    def __init__(self, log, key):
        self.log, self.key = log, key

    def unregister(self):
        self.log.append(("unregister", self.key))


class BusyClipboard:
    def change_count(self):
        return 0

    def snapshot(self):
        raise ClipboardBusy("clipboard busy")


class FakeKeyboard:
    def __init__(self):
        self.masked, self.pressed = 0, []

    def wait_for_modifiers_released(self, timeout):
        return True

    def press(self, key):
        self.pressed.append(key)

    def mask_modifier_release(self):
        self.masked += 1


def make_app(tmp_path, *, taken=(), log=None, notes=None, beeps=None, keyboard=None):
    log = [] if log is None else log

    def register(callback, *, virtual_key, modifiers):
        if virtual_key in taken:
            text = shortcut_from_virtual_key(virtual_key, modifiers).display(WINDOWS)
            raise HotkeyUnavailable(f"{text} is already used by another app.")
        log.append(("register", virtual_key, modifiers))
        return FakeRegistration(log, virtual_key)

    tray = TrayApp(tmp_path, register=register, clipboard=BusyClipboard(),
                   own_app_is_active=lambda: False, frontmost_app=lambda: "notepad.exe",
                   keyboard=keyboard or FakeKeyboard(),
                   beep=lambda: (beeps if beeps is not None else []).append(1),
                   notify=(notes if notes is not None else []).append, sleep=lambda seconds: None)
    tray.log = log
    return tray


def test_menu_titles(tmp_path):
    assert make_app(tmp_path).menu_titles() == [
        "Show Cheatsheet", "Open decorators.json", "Settings…", "Quit Prompt Decorators"]


def test_apply_settings_registers_both_default_hotkeys(tmp_path):
    tray = make_app(tmp_path)
    tray.start()
    assert tray.log == [("register", 0x45, 6), ("register", 0x44, 6)]


def test_menu_shows_the_cheatsheet_shortcut(tmp_path):
    tray = make_app(tmp_path)
    tray.start()
    assert tray._show_action.text() == "Show Cheatsheet\tCtrl+Shift+D"


def test_taken_cheatsheet_shortcut_is_reported_and_expand_still_works(tmp_path):
    notes = []
    tray = make_app(tmp_path, taken={0x44}, notes=notes)
    tray.start()
    assert notes[0] == "Ctrl+Shift+D is already used by another app. Choose another shortcut in Settings."
    assert tray.log == [("register", 0x45, 6)]          # expand registered, never unregistered


def test_resume_reports_every_taken_shortcut_in_one_error(tmp_path):
    tray = make_app(tmp_path, taken={0x44, 0x45})
    tray.start()
    tray.pause_hotkeys()
    with pytest.raises(HotkeyUnavailable) as caught:
        tray.resume_hotkeys()
    assert str(caught.value) == ("Ctrl+Shift+E is already used by another app. "
                                 "Ctrl+Shift+D is already used by another app.")


def test_first_run_notifies_where_the_icon_is(tmp_path):
    notes = []
    make_app(tmp_path, notes=notes).start()
    assert notes == [FIRST_RUN]
    again = []
    make_app(tmp_path, notes=again).start()                # decorators.json exists now
    assert again == []


def test_alt_shortcut_masks_the_modifier_release(tmp_path):
    settings = replace(default_settings(WINDOWS), expand=Shortcut(0x4B, MOD_CONTROL | MOD_ALT, "K"))
    save_settings(settings, tmp_path / "settings.json", WINDOWS)
    keyboard = FakeKeyboard()
    tray = make_app(tmp_path, keyboard=keyboard)
    tray.start()
    tray.on_expand()
    assert keyboard.masked == 1


def test_default_shortcut_does_not_mask(tmp_path):
    keyboard = FakeKeyboard()
    tray = make_app(tmp_path, keyboard=keyboard)
    tray.start()
    tray.on_expand()
    assert keyboard.masked == 0


def test_expand_os_error_beeps_and_app_survives(tmp_path, capsys):
    beeps = []
    tray = make_app(tmp_path, beeps=beeps)
    tray.start()
    tray.on_expand()
    assert beeps == [1]
    assert "clipboard busy" in capsys.readouterr().err


def test_left_click_opens_the_cheatsheet(tmp_path):
    tray = make_app(tmp_path)
    tray.start()
    tray.tray_icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert tray._cheatsheet.window.isVisible()
    tray._cheatsheet.window.close()


def test_settings_window_uses_the_windows_shortcuts(tmp_path):
    tray = make_app(tmp_path)
    tray.start()
    tray.show_settings()
    assert tray._settings_window.buttons["expand"].text() == "Ctrl+Shift+E"
    tray._settings_window.window.close()


def test_open_user_file_uses_notepad(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(tray_module.subprocess, "Popen", lambda args: calls.append(args))
    make_app(tmp_path).open_user_file()
    assert calls == [["notepad.exe", str(tmp_path / "decorators.json")]]


@pytest.mark.skipif(sys.platform != "win32", reason="main() picks the app by platform")
def test_main_check_on_windows(tmp_path, capsys):
    from prompt_decorators.main import main

    assert main(["--check"], user_dir=tmp_path) == 0
    assert capsys.readouterr().out == "OK: 14 decorators, tray menu and cheatsheet built\n"


def test_app_icon_check_passes_with_the_bundled_icon():
    tray_module.check_app_icon()


def test_app_icon_check_fails_without_the_icon(tmp_path, monkeypatch):
    monkeypatch.setattr(tray_module, "_ICON", tmp_path / "missing.ico")
    with pytest.raises(RuntimeError, match="missing.ico"):
        tray_module.check_app_icon()
