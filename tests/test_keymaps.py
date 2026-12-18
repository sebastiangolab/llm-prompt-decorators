import json

from prompt_decorators.keymaps import (
    CMD, MAC, MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, OPTION, SHIFT, WINDOWS,
)
from prompt_decorators.settings import (
    Settings, Shortcut, default_settings, load_settings, save_settings, shortcut_from_virtual_key,
    validate, warning,
)

DEFAULT_MAC = default_settings(MAC)
ALTGR = "Ctrl+Alt shortcuts block typing AltGr characters (such as ę or €) on many keyboard layouts."


def test_windows_display_order_and_separator():
    assert Shortcut(0x45, MOD_CONTROL | MOD_SHIFT, "E").display(WINDOWS) == "Ctrl+Shift+E"
    assert Shortcut(0x45, MOD_WIN | MOD_CONTROL | MOD_ALT | MOD_SHIFT, "E").display(WINDOWS) == (
        "Win+Ctrl+Alt+Shift+E")


def test_windows_defaults():
    assert default_settings(WINDOWS) == Settings(Shortcut(0x45, 6, "E"), Shortcut(0x44, 6, "D"))


def test_windows_needs_ctrl_alt_or_win():
    s = Settings(Shortcut(0x45, MOD_SHIFT, "E"), Shortcut(0x44, 6, "D"))
    assert validate(s, WINDOWS) == "Shift+E: a shortcut needs Ctrl, Alt or Win."


def test_windows_rejects_f12():
    s = Settings(Shortcut(0x7B, MOD_CONTROL, "F12"), Shortcut(0x44, 6, "D"))
    assert validate(s, WINDOWS) == "Ctrl+F12: this key cannot be used in a shortcut."


def test_windows_rejects_a_lone_modifier_key():
    s = Settings(Shortcut(0x10, MOD_CONTROL, "Shift"), Shortcut(0x44, 6, "D"))
    assert validate(s, WINDOWS) == "Ctrl+Shift: this key cannot be used in a shortcut."


def test_windows_defaults_are_valid():
    assert validate(default_settings(WINDOWS), WINDOWS) is None


def test_mac_rejects_codes_outside_carbon_range():      # the old check was dead code
    s = Settings(Shortcut(200, CMD | SHIFT, "X"), DEFAULT_MAC.cheatsheet)
    assert validate(s, MAC) == "⇧⌘X: this key cannot be used in a shortcut."


def test_ctrl_alt_warns_about_altgr_on_windows_only():
    assert warning(Shortcut(0x45, MOD_CONTROL | MOD_ALT, "E"), WINDOWS) == ALTGR
    assert warning(Shortcut(0x45, MOD_CONTROL | MOD_SHIFT, "E"), WINDOWS) is None
    assert warning(Shortcut(14, CMD | OPTION, "E"), MAC) is None


def test_windows_json_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(default_settings(WINDOWS), path, WINDOWS)
    assert json.loads(path.read_text(encoding="utf-8"))["expand"]["modifiers"] == ["ctrl", "shift"]
    assert load_settings(path, WINDOWS) == (default_settings(WINDOWS), None)


def test_mac_modifier_names_are_rejected_on_windows(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"expand": {"key_code": 14, "modifiers": ["cmd", "shift"], "key": "E"}}',
                    encoding="utf-8")
    settings, error = load_settings(path, WINDOWS)
    assert settings == default_settings(WINDOWS) and "Invalid settings file" in error


def test_shortcut_from_virtual_key_labels():
    assert shortcut_from_virtual_key(0x45, 6) == Shortcut(0x45, 6, "E")
    assert shortcut_from_virtual_key(0x31, 2).key == "1"
    assert shortcut_from_virtual_key(0x70, 2).key == "F1"
    assert shortcut_from_virtual_key(0x25, 2).key == "Left"
    assert shortcut_from_virtual_key(0xBA, 2).key == "Key 186"
