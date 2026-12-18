import pytest
from AppKit import NSApplication

from prompt_decorators.config import add_decorator, ensure_user_file, load_config, save_config
from prompt_decorators.settings import CMD, CONTROL, Shortcut, default_settings
from prompt_decorators.macos.settings_window import SettingsWindow
from prompt_decorators.settings_model import SettingsModel


@pytest.fixture(scope="module", autouse=True)
def app():
    return NSApplication.sharedApplication()


@pytest.fixture
def win(tmp_path):
    calls = []
    model = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path),
                          apply=lambda s: calls.append("apply"), on_restored=lambda: calls.append("restored"))
    answer = {"yes": True}
    w = SettingsWindow(model, pause=lambda: calls.append("pause"), resume=lambda: calls.append("resume"),
                       confirm_restore=lambda: answer["yes"])
    w.calls, w.answer = calls, answer
    yield w
    w.cancel_recording()
    if w.window is not None:
        w.window.orderOut_(None)


def test_buttons_show_the_current_shortcuts(win):
    win.show()
    assert win.buttons["expand"].title() == "⇧⌘E"
    assert win.buttons["cheatsheet"].title() == "⌥⌘E"


def test_recording_pauses_hotkeys_saves_and_resumes(win):
    win.show()
    win.start_recording("expand")
    assert win.calls == ["pause"] and "Type" in win.buttons["expand"].title()
    win.finish_recording(Shortcut(17, CMD | CONTROL, "T"))
    assert win.calls == ["pause", "apply", "resume"]
    assert win.buttons["expand"].title() == "⌃⌘T" and win.recording is None


def test_invalid_recording_shows_error_and_keeps_old_shortcut(win):
    win.show()
    win.start_recording("expand")
    win.finish_recording(default_settings().cheatsheet)
    assert "different" in win.status_label.stringValue()
    assert win.buttons["expand"].title() == "⇧⌘E" and win.calls == ["pause", "resume"]


def test_cancel_recording_restores_title_and_hotkeys(win):
    win.show()
    win.start_recording("cheatsheet")
    win.cancel_recording()
    assert win.buttons["cheatsheet"].title() == "⌥⌘E" and win.calls == ["pause", "resume"]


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
    assert "decorators.backup-" in win.status_label.stringValue()
