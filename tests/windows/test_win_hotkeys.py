import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.windows import win32
from prompt_decorators.windows.hotkeys import Hotkeys
from prompt_decorators.windows.message_window import MessageWindow

F24, ALL_MODIFIERS = 0x87, 15    # Win+Ctrl+Alt+Shift+F24: nothing else uses it


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    w = MessageWindow()
    yield w
    w.destroy()


@pytest.fixture
def hotkeys(window):
    return Hotkeys(window)


def press(window, registration):
    """Deliver WM_HOTKEY the way Windows does: posted to the window, then the Qt loop runs."""
    win32.PostMessageW(window.hwnd, win32.WM_HOTKEY, registration.id, 0)
    QCoreApplication.processEvents()


def test_wm_hotkey_reaches_the_callback_through_the_qt_loop(window, hotkeys):
    calls = []
    reg = hotkeys.register(lambda: calls.append(1), virtual_key=F24, modifiers=ALL_MODIFIERS)
    press(window, reg)
    assert calls == [1]
    reg.unregister()


def test_a_taken_combination_raises_hotkey_unavailable(hotkeys):
    first = hotkeys.register(lambda: None, virtual_key=F24, modifiers=ALL_MODIFIERS)
    try:
        with pytest.raises(HotkeyUnavailable,
                           match=r"^Win\+Ctrl\+Alt\+Shift\+F24 is already used by another app\.$"):
            hotkeys.register(lambda: None, virtual_key=F24, modifiers=ALL_MODIFIERS)
    finally:
        first.unregister()


def test_unregister_frees_the_combination(hotkeys):
    hotkeys.register(lambda: None, virtual_key=F24, modifiers=ALL_MODIFIERS).unregister()
    again = hotkeys.register(lambda: None, virtual_key=F24, modifiers=ALL_MODIFIERS)
    again.unregister()


def test_exception_in_callback_is_logged_and_next_hotkey_still_works(window, hotkeys, capsys):
    calls = []

    def callback():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom in hotkey callback")

    reg = hotkeys.register(callback, virtual_key=F24, modifiers=ALL_MODIFIERS)
    try:
        press(window, reg)
        assert "boom in hotkey callback" in capsys.readouterr().err
        press(window, reg)
        assert calls == [1, 1]
    finally:
        reg.unregister()


def test_a_failure_that_is_not_a_taken_shortcut_says_so(app):
    """Only ERROR_HOTKEY_ALREADY_REGISTERED means another app has the shortcut."""
    window = MessageWindow()
    hotkeys = Hotkeys(window)
    gone = window.hwnd
    window.destroy()
    window.hwnd = gone                      # a window handle Windows no longer knows
    with pytest.raises(HotkeyUnavailable, match=r"cannot be used as a shortcut \(Windows error \d+\)"):
        hotkeys.register(lambda: None, virtual_key=F24, modifiers=ALL_MODIFIERS)
