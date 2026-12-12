import pytest
from AppKit import NSApplication, NSStatusBar

from prompt_decorators.menu_bar import MenuBarApp


@pytest.fixture(scope="module", autouse=True)
def app():
    return NSApplication.sharedApplication()


def test_menu_titles_when_trusted(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    assert app.menu_titles() == ["Show Cheatsheet", "Open decorators.json", "Quit Prompt Decorators"]


def test_menu_offers_permission_when_untrusted(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: False)
    assert "Grant Accessibility Permission…" in app.menu_titles()


def test_status_item_uses_template_symbol(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    app.create_status_item()
    try:
        assert app.status_item.button().image().isTemplate()
    finally:
        NSStatusBar.systemStatusBar().removeStatusItem_(app.status_item)


def test_register_hotkey_accepts_bound_method():
    from prompt_decorators.clipboard_hotkey import register_hotkey

    class Owner:
        def act(self):
            pass

    # F19 + Cmd+Shift+Option+Control: practically never bound by anything else.
    reg = register_hotkey(Owner().act, virtual_key=0x50, modifiers=256 | 512 | 2048 | 4096)
    reg.unregister()


def test_edit_menu_gives_text_fields_standard_shortcuts():
    from prompt_decorators.menu_bar import install_edit_menu

    application = NSApplication.sharedApplication()
    install_edit_menu(application)
    edit = application.mainMenu().itemArray()[0].submenu()
    shortcuts = {str(i.action()): str(i.keyEquivalent()) for i in edit.itemArray() if i.action()}
    assert shortcuts["cut:"] == "x" and shortcuts["copy:"] == "c" and shortcuts["paste:"] == "v"
    assert shortcuts["selectAll:"] == "a" and shortcuts["undo:"] == "z"
    assert "redo:" in shortcuts


def test_expand_hotkey_ignored_while_our_window_is_active(tmp_path):
    beeps, runs = [], []
    app = MenuBarApp(tmp_path, is_trusted=lambda: True, app_is_active=lambda: True)
    app.on_expand_hotkey(expander=type("E", (), {"run": lambda self: runs.append(1)})(),
                         beep=lambda: beeps.append(1))
    assert runs == [] and beeps == [1]


class _SlowExpander:
    """Each run takes `duration` on the fake clock, like a copy that times out in an empty field."""

    def __init__(self, clock: list[float], duration: float) -> None:
        self.clock, self.duration, self.runs = clock, duration, 0

    def run(self):
        from prompt_decorators.clipboard_hotkey import ExpandResult
        self.runs += 1
        self.clock[0] += self.duration
        return ExpandResult.NOTHING_COPIED


def test_presses_queued_during_an_expansion_are_dropped(tmp_path):
    now = [100.0]
    app = MenuBarApp(tmp_path, is_trusted=lambda: True, app_is_active=lambda: False,
                     clock=lambda: now[0], frontmost_bundle_id=lambda: "com.apple.TextEdit")
    expander, beeps = _SlowExpander(now, 2.0), []
    for _ in range(5):   # rage-clicking: the queued presses arrive right after the first run
        app.on_expand_hotkey(expander, beep=lambda: beeps.append(1))
        now[0] += 0.01
    assert expander.runs == 1 and len(beeps) == 1

    now[0] += 1.0        # a deliberate press later still works
    app.on_expand_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 2


@pytest.mark.parametrize("bundle_id", ["com.apple.Terminal", "com.googlecode.iterm2",
                                       "com.mitchellh.ghostty", "dev.warp.Warp-Stable"])
def test_expand_hotkey_beeps_in_terminal_apps(tmp_path, bundle_id):
    now, beeps = [0.0], []
    app = MenuBarApp(tmp_path, is_trusted=lambda: True, app_is_active=lambda: False,
                     frontmost_bundle_id=lambda: bundle_id)
    expander = _SlowExpander(now, 0.0)
    app.on_expand_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 0 and beeps == [1]


def test_expand_hotkey_runs_in_other_apps(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True, app_is_active=lambda: False,
                     frontmost_bundle_id=lambda: "com.apple.TextEdit")
    expander = _SlowExpander([0.0], 0.0)
    app.on_expand_hotkey(expander, beep=lambda: None)
    assert expander.runs == 1
