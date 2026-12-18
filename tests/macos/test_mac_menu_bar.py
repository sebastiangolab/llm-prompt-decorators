import pytest
from AppKit import NSApplication, NSStatusBar

from prompt_decorators.macos.menu_bar import MenuBarApp


@pytest.fixture(scope="module", autouse=True)
def app():
    return NSApplication.sharedApplication()


def test_menu_titles_when_trusted(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    assert app.menu_titles() == ["Show Cheatsheet", "Open decorators.json", "Settings…",
                                 "Quit Prompt Decorators"]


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
    from prompt_decorators.macos.hotkeys import register_hotkey

    class Owner:
        def act(self):
            pass

    # F19 + Cmd+Shift+Option+Control: practically never bound by anything else.
    reg = register_hotkey(Owner().act, virtual_key=0x50, modifiers=256 | 512 | 2048 | 4096)
    reg.unregister()


def test_edit_menu_gives_text_fields_standard_shortcuts():
    from prompt_decorators.macos.menu_bar import install_edit_menu

    application = NSApplication.sharedApplication()
    install_edit_menu(application)
    edit = application.mainMenu().itemArray()[0].submenu()
    shortcuts = {str(i.action()): str(i.keyEquivalent()) for i in edit.itemArray() if i.action()}
    assert shortcuts["cut:"] == "x" and shortcuts["copy:"] == "c" and shortcuts["paste:"] == "v"
    assert shortcuts["selectAll:"] == "a" and shortcuts["undo:"] == "z"
    assert "redo:" in shortcuts


def test_on_expand_hotkey_delegates_to_the_gate(tmp_path):
    beeps, runs = [], []
    app = MenuBarApp(tmp_path, is_trusted=lambda: True, app_is_active=lambda: False,
                     frontmost_bundle_id=lambda: "com.apple.Terminal")
    app.on_expand_hotkey(expander=type("E", (), {"run": lambda self: runs.append(1)})(),
                         beep=lambda: beeps.append(1))
    assert runs == [] and beeps == [1]


class _FakeRegistration:
    def __init__(self, log, key, mods):
        self.log, self.key, self.mods = log, key, mods
        log.append(("register", key, mods))

    def unregister(self):
        self.log.append(("unregister", self.key, self.mods))


def test_apply_settings_reregisters_both_hotkeys_and_updates_the_menu(tmp_path):
    from prompt_decorators.settings import CMD, CONTROL, Settings, Shortcut, default_settings

    log = []
    app = MenuBarApp(tmp_path, is_trusted=lambda: True,
                     register=lambda cb, *, virtual_key, modifiers: _FakeRegistration(log, virtual_key, modifiers))
    defaults = default_settings()
    app.apply_settings(defaults)
    assert log == [("register", 14, 768), ("register", 14, 2304)]
    log.clear()
    app.apply_settings(Settings(defaults.expand, Shortcut(17, CMD | CONTROL, "T")))
    assert log == [("unregister", 14, 768), ("unregister", 14, 2304),
                   ("register", 14, 768), ("register", 17, CMD | CONTROL)]
    show = app.menu.itemArray()[0]
    assert str(show.keyEquivalent()) == "t"


def test_pause_and_resume_hotkeys_while_recording(tmp_path):
    from prompt_decorators.settings import default_settings

    log = []
    app = MenuBarApp(tmp_path, is_trusted=lambda: True,
                     register=lambda cb, *, virtual_key, modifiers: _FakeRegistration(log, virtual_key, modifiers))
    app.apply_settings(default_settings())
    log.clear()
    app.pause_hotkeys()
    assert [e[0] for e in log] == ["unregister", "unregister"]
    app.resume_hotkeys()
    assert [e[0] for e in log[2:]] == ["register", "register"]


def test_settings_menu_item_has_no_shortcut(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    settings = [i for i in app.menu.itemArray() if str(i.title()) == "Settings…"][0]
    assert str(settings.keyEquivalent()) == ""


def test_quit_menu_item_has_no_shortcut(tmp_path):
    app = MenuBarApp(tmp_path, is_trusted=lambda: True)
    quit_item = [i for i in app.menu.itemArray() if str(i.title()) == "Quit Prompt Decorators"][0]
    assert str(quit_item.keyEquivalent()) == ""
    assert str(quit_item.action()) == "terminate:"
