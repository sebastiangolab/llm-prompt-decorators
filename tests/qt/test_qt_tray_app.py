"""The tray app with fake Windows pieces: runs wherever Qt does."""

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
TAKEN_D = "Ctrl+Shift+D is already used by another app. Choose another shortcut in Settings."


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


class Fakes:
    """Records what the tray app asks of Windows."""

    def __init__(self, taken=()):
        self.taken = set(taken)
        self.log, self.callbacks, self.notes, self.beeps = [], {}, [], 0
        self.keyboard = FakeKeyboard()

    def register(self, callback, *, virtual_key, modifiers):
        if virtual_key in self.taken:
            text = shortcut_from_virtual_key(virtual_key, modifiers).display(WINDOWS)
            raise HotkeyUnavailable(f"{text} is already used by another app.")
        self.log.append(("register", virtual_key, modifiers))
        self.callbacks[virtual_key] = callback
        return FakeRegistration(self.log, virtual_key)

    def beep(self):
        self.beeps += 1

    def app(self, user_dir):
        return TrayApp(user_dir, register=self.register, clipboard=BusyClipboard(),
                       keyboard=self.keyboard, own_app_is_active=lambda: False,
                       frontmost_app=lambda: "notepad.exe", beep=self.beep,
                       sleep=lambda seconds: None, notify=self.notes.append)


def started(tmp_path, fakes=None):
    fakes = fakes or Fakes()
    tray = fakes.app(tmp_path)
    tray.start()
    return tray, fakes


def test_menu_titles(tmp_path):
    assert Fakes().app(tmp_path).menu_titles() == [
        "Show Cheatsheet", "Open decorators.json", "Settings…", "Quit Prompt Decorators"]


def test_start_registers_both_default_hotkeys(tmp_path):
    _, fakes = started(tmp_path)
    assert fakes.log == [("register", 0x45, 6), ("register", 0x44, 6)]


def test_menu_shows_the_cheatsheet_shortcut(tmp_path):
    tray, _ = started(tmp_path)
    assert tray.show_action.text() == "Show Cheatsheet\tCtrl+Shift+D"


def test_taken_cheatsheet_shortcut_is_reported_and_expand_still_works(tmp_path):
    _, fakes = started(tmp_path, Fakes(taken={0x44}))
    assert fakes.notes[0].startswith(TAKEN_D + "\n")
    assert fakes.log == [("register", 0x45, 6)]          # expand registered, never unregistered


def test_startup_messages_arrive_as_one_notification(tmp_path):
    _, fakes = started(tmp_path, Fakes(taken={0x44}))
    assert fakes.notes == [TAKEN_D + "\n" + FIRST_RUN]   # a later notice would hide an earlier one


def test_broken_settings_file_is_shown_and_the_defaults_are_used(tmp_path):
    (tmp_path / "settings.json").write_text("{", encoding="utf-8")
    _, fakes = started(tmp_path)
    assert fakes.notes[0].startswith("Invalid settings file")
    assert fakes.log == [("register", 0x45, 6), ("register", 0x44, 6)]


def test_resume_reports_every_taken_shortcut_in_one_error(tmp_path):
    tray, _ = started(tmp_path, Fakes(taken={0x44, 0x45}))
    tray.pause_hotkeys()
    with pytest.raises(HotkeyUnavailable) as caught:
        tray.resume_hotkeys()
    assert str(caught.value) == ("Ctrl+Shift+E is already used by another app. "
                                 "Ctrl+Shift+D is already used by another app.")


def test_first_run_notifies_where_the_icon_is(tmp_path):
    _, fakes = started(tmp_path)
    assert fakes.notes == [FIRST_RUN]
    _, again = started(tmp_path)                           # decorators.json exists now
    assert again.notes == []


def test_alt_shortcut_masks_the_modifier_release(tmp_path):
    settings = replace(default_settings(WINDOWS), expand=Shortcut(0x4B, MOD_CONTROL | MOD_ALT, "K"))
    save_settings(settings, tmp_path / "settings.json", WINDOWS)
    tray, fakes = started(tmp_path)
    fakes.callbacks[0x4B]()
    assert fakes.keyboard.masked == 1


def test_alt_in_the_cheatsheet_shortcut_is_masked_too(tmp_path):
    settings = replace(default_settings(WINDOWS), cheatsheet=Shortcut(0x44, MOD_CONTROL | MOD_ALT, "D"))
    save_settings(settings, tmp_path / "settings.json", WINDOWS)
    tray, fakes = started(tmp_path)
    fakes.callbacks[0x44]()
    assert fakes.keyboard.masked == 1
    tray.cheatsheet.window.close()


def test_default_shortcut_does_not_mask(tmp_path):
    tray, fakes = started(tmp_path)
    tray.on_expand()
    assert fakes.keyboard.masked == 0


def test_expand_os_error_beeps_and_app_survives(tmp_path, capsys):
    tray, fakes = started(tmp_path)
    tray.on_expand()
    assert fakes.beeps == 1
    assert "clipboard busy" in capsys.readouterr().err


def test_left_click_opens_the_cheatsheet(tmp_path):
    tray, _ = started(tmp_path)
    tray.tray_icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert tray.cheatsheet.window.isVisible()
    tray.cheatsheet.window.close()


def test_settings_window_uses_the_windows_shortcuts(tmp_path):
    tray, _ = started(tmp_path)
    tray.show_settings()
    assert tray.settings_window.buttons["expand"].text() == "Ctrl+Shift+E"
    tray.settings_window.window.close()


def test_open_user_file_uses_notepad(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(tray_module.subprocess, "Popen", lambda args: calls.append(args))
    Fakes().app(tmp_path).open_user_file()
    assert calls == [["notepad.exe", str(tmp_path / "decorators.json")]]


def test_app_icon_check_passes_with_the_bundled_icon():
    tray_module.check_app_icon()


def test_app_icon_check_fails_without_the_icon(tmp_path, monkeypatch):
    monkeypatch.setattr(tray_module, "_ICON", tmp_path / "missing.ico")
    with pytest.raises(RuntimeError, match="missing.ico"):
        tray_module.check_app_icon()
