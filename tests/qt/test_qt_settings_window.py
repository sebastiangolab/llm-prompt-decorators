import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from prompt_decorators.config import add_decorator, ensure_user_file, load_config, save_config
from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, WINDOWS
from prompt_decorators.qt.settings_window import SettingsWindow, qt_modifiers_to_mask
from prompt_decorators.settings import Shortcut, default_settings
from prompt_decorators.settings_model import SettingsModel

CTRL, SHIFT, ALT = (Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier,
                    Qt.KeyboardModifier.AltModifier)
TAKEN = 0x4B   # K: the fake system says another app holds Ctrl+Shift+K


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(tmp_path):
    calls = []

    def apply(settings):
        calls.append("apply")
        if settings.expand.key_code == TAKEN and settings.expand.modifiers == MOD_CONTROL | MOD_SHIFT:
            raise HotkeyUnavailable("Ctrl+Shift+K is already used by another app.")

    model = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path),
                          apply=apply, on_restored=lambda: calls.append("restored"), keymap=WINDOWS)
    answer = {"yes": True}
    w = SettingsWindow(model, pause=lambda: calls.append("pause"), resume=lambda: calls.append("resume"),
                       confirm_restore=lambda: answer["yes"])
    w.calls, w.answer = calls, answer
    yield w
    w.cancel_recording()
    if w.window is not None:
        w.window.close()


def key_event(vk, qt_key, mods):
    return QKeyEvent(QEvent.Type.KeyPress, qt_key, mods, 0, vk, 0, "")


def test_window_title(win):
    win.show()
    assert win.window.windowTitle() == "Prompt Decorators Settings"


def test_buttons_show_the_current_shortcuts(win):
    win.show()
    assert win.buttons["expand"].text() == "Ctrl+Shift+E"
    assert win.buttons["cheatsheet"].text() == "Ctrl+Shift+D"


def test_recording_pauses_hotkeys_saves_and_resumes(win):
    win.show()
    win.start_recording("expand")
    assert win.calls == ["pause"] and "Type" in win.buttons["expand"].text()
    assert win.status_label.text() == "Press the new shortcut, or Esc to cancel."
    win.finish_recording(Shortcut(0x54, MOD_CONTROL | MOD_ALT | MOD_SHIFT, "T"))
    assert win.calls == ["pause", "apply", "resume"]
    assert win.buttons["expand"].text() == "Ctrl+Alt+Shift+T" and win.recording is None


def test_invalid_recording_shows_error_and_keeps_old_shortcut(win):
    win.show()
    win.start_recording("expand")
    win.finish_recording(default_settings(WINDOWS).cheatsheet)
    assert "different" in win.status_label.text()
    assert "c62828" in win.status_label.styleSheet()          # errors are red
    assert win.buttons["expand"].text() == "Ctrl+Shift+E" and win.calls == ["pause", "resume"]


def test_cancel_recording_restores_title_and_hotkeys(win):
    win.show()
    win.start_recording("cheatsheet")
    win.cancel_recording()
    assert win.buttons["cheatsheet"].text() == "Ctrl+Shift+D" and win.calls == ["pause", "resume"]


def test_restore_decorators_needs_confirmation(win, tmp_path):
    path = tmp_path / "decorators.json"
    save_config(add_decorator(load_config(path), "mine", "d", "Mine."), path)
    win.show()
    win.answer["yes"] = False
    win.restore_decorators()
    assert "mine" in load_config(path).decorators and "restored" not in win.calls
    win.answer["yes"] = True
    win.restore_decorators()
    assert "mine" not in load_config(path).decorators and "restored" in win.calls
    assert "decorators.backup-" in win.status_label.text()


def test_reset_shortcuts_restores_the_windows_defaults(win):
    win.show()
    win.start_recording("expand")
    win.finish_recording(Shortcut(0x54, MOD_CONTROL | MOD_SHIFT, "T"))
    win.reset_shortcuts()
    assert win.buttons["expand"].text() == "Ctrl+Shift+E"
    assert win.status_label.text() == "Shortcuts reset to the defaults."


def test_recorded_key_event_uses_the_windows_virtual_key(win):
    win.show()
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(0x4C, Qt.Key.Key_L, CTRL | SHIFT))
    assert win.model.settings.expand == Shortcut(0x4C, MOD_CONTROL | MOD_SHIFT, "L")
    assert win.status_label.text() == "Saved: Ctrl+Shift+L"


def test_lone_modifier_press_keeps_recording(win):
    win.show()
    win.start_recording("expand")
    for vk, key in ((0x11, Qt.Key.Key_Control), (0x10, Qt.Key.Key_Shift), (0x12, Qt.Key.Key_Alt),
                    (0x5B, Qt.Key.Key_Meta)):
        QApplication.sendEvent(win.window, key_event(vk, key, CTRL))
    assert win.recording == "expand" and win.calls == ["pause"]


def test_esc_cancels_recording(win):
    win.show()
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(0x1B, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert win.recording is None and win.calls == ["pause", "resume"]
    assert win.buttons["expand"].text() == "Ctrl+Shift+E"


def test_plain_tab_is_recorded_not_used_to_move_focus(win):
    win.show()
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(0x09, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier))
    assert "needs Ctrl, Alt or Win" in win.status_label.text()


def test_ctrl_alt_shortcut_saves_with_the_altgr_warning(win):
    win.show()
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(0x4B, Qt.Key.Key_K, CTRL | ALT))
    assert win.status_label.text() == (
        "Saved: Ctrl+Alt+K Ctrl+Alt shortcuts block typing AltGr characters "
        "(such as ę or €) on many keyboard layouts.")


def test_taken_shortcut_shows_the_error_and_keeps_the_old_one(win):
    win.show()
    win.start_recording("expand")
    QApplication.sendEvent(win.window, key_event(TAKEN, Qt.Key.Key_K, CTRL | SHIFT))
    assert win.status_label.text() == "Ctrl+Shift+K is already used by another app."
    assert "c62828" in win.status_label.styleSheet()
    assert win.buttons["expand"].text() == "Ctrl+Shift+E"
    assert win.model.settings.expand == default_settings(WINDOWS).expand


def test_closing_the_window_cancels_recording(win):
    win.show()
    win.start_recording("expand")
    win.window.close()
    assert win.recording is None and win.calls == ["pause", "resume"]


def test_qt_modifiers_to_mask():
    meta = Qt.KeyboardModifier.MetaModifier
    assert qt_modifiers_to_mask(CTRL | ALT | SHIFT | meta) == MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_WIN
    assert qt_modifiers_to_mask(Qt.KeyboardModifier.NoModifier) == 0


def test_show_brings_back_a_minimized_window(win):
    win.show()
    win.window.showMinimized()
    win.show()
    assert not win.window.isMinimized()
