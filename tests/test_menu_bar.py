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
