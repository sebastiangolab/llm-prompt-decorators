import json
from datetime import datetime

import pytest

from prompt_decorators.config import ensure_user_file, load_config, restore_defaults, save_config, add_decorator
from prompt_decorators.keymaps import MAC
from prompt_decorators.settings import (
    CMD, CONTROL, OPTION, SHIFT, Settings, Shortcut,
    default_settings, load_settings, save_settings, shortcut_from_event, validate,
)

# These tests pin the macOS keymap explicitly, so they also run on Windows.
E = 14
DEFAULT_SETTINGS = default_settings(MAC)


def test_default_shortcuts_are_the_original_ones():
    assert DEFAULT_SETTINGS.expand == Shortcut(E, CMD | SHIFT, "E")
    assert DEFAULT_SETTINGS.cheatsheet == Shortcut(E, CMD | OPTION, "E")


def test_shortcut_display_uses_mac_symbols_in_standard_order():
    assert Shortcut(E, CMD | SHIFT | OPTION | CONTROL, "E").display(MAC) == "⌃⌥⇧⌘E"
    assert Shortcut(E, CMD | SHIFT, "E").display(MAC) == "⇧⌘E"


def test_missing_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path / "settings.json", MAC) == (DEFAULT_SETTINGS, None)


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(expand=Shortcut(17, CMD | CONTROL, "T"), cheatsheet=DEFAULT_SETTINGS.cheatsheet)
    save_settings(s, path, MAC)
    assert load_settings(path, MAC) == (s, None)
    assert json.loads(path.read_text())["expand"] == {"key_code": 17, "modifiers": ["control", "cmd"], "key": "T"}


def test_saved_settings_use_lf(tmp_path):
    path = tmp_path / "settings.json"
    save_settings(DEFAULT_SETTINGS, path, MAC)
    assert b"\r\n" not in path.read_bytes()


@pytest.mark.parametrize("content", ["{", "[]", '{"expand": {"key_code": "x"}}',
                                     '{"expand": {"key_code": 14, "modifiers": ["hyper"], "key": "E"}}'])
def test_broken_file_falls_back_to_defaults_with_an_error(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_text(content)
    settings, error = load_settings(path, MAC)
    assert settings == DEFAULT_SETTINGS and "settings.json" in error


def test_partial_file_keeps_the_other_default(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"expand": {"key_code": 17, "modifiers": ["cmd", "control"], "key": "T"}}')
    settings, error = load_settings(path, MAC)
    assert error is None and settings.cheatsheet == DEFAULT_SETTINGS.cheatsheet


@pytest.mark.parametrize("shortcut", [Shortcut(E, 0, "E"), Shortcut(E, SHIFT, "E")])
def test_validate_needs_cmd_control_or_option(shortcut):
    assert "Cmd, Control or Option" in validate(Settings(shortcut, DEFAULT_SETTINGS.cheatsheet), MAC)


def test_validate_rejects_the_same_shortcut_twice():
    assert "different" in validate(Settings(DEFAULT_SETTINGS.expand, DEFAULT_SETTINGS.expand), MAC)
    assert validate(DEFAULT_SETTINGS, MAC) is None


def test_shortcut_from_event_flags_and_key_names():
    ns_cmd, ns_shift, ns_option, ns_control = 1 << 20, 1 << 17, 1 << 19, 1 << 18
    assert shortcut_from_event(14, ns_cmd | ns_shift, "e") == Shortcut(E, CMD | SHIFT, "E")
    assert shortcut_from_event(122, ns_option | ns_control, "") == Shortcut(122, OPTION | CONTROL, "F1")
    assert shortcut_from_event(49, ns_cmd, " ").key == "Space"


def test_restore_defaults_backs_up_then_replaces(tmp_path):
    path = ensure_user_file(tmp_path)
    save_config(add_decorator(load_config(path), "mine", "d", "Mine."), path)
    mine = path.read_text(encoding="utf-8")
    backup = restore_defaults(path, now=lambda: datetime(2026, 12, 11, 9, 30, 5))
    assert backup.name == "decorators.backup-20261211-093005.json"
    assert backup.read_text(encoding="utf-8") == mine
    assert "mine" not in load_config(path).decorators and len(load_config(path).decorators) == 14


def test_restore_defaults_works_when_the_file_is_broken(tmp_path):
    path = ensure_user_file(tmp_path)
    path.write_text("{", encoding="utf-8")
    backup = restore_defaults(path)
    assert backup.read_text(encoding="utf-8") == "{"
    assert len(load_config(path).decorators) == 14


# --- SettingsModel -----------------------------------------------------------

from prompt_decorators.settings_window import SettingsModel  # noqa: E402


@pytest.fixture
def smodel(tmp_path):
    applied, restored = [], []
    m = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path),
                      apply=applied.append, on_restored=lambda: restored.append(1))
    m.applied, m.restored = applied, restored
    return m


def test_model_starts_with_defaults(smodel):
    assert smodel.settings == DEFAULT_SETTINGS and smodel.error is None


def test_set_shortcut_saves_and_applies(smodel, tmp_path):
    new = Shortcut(17, CMD | CONTROL, "T")
    assert smodel.set_shortcut("expand", new) is None
    assert smodel.settings.expand == new and smodel.applied == [smodel.settings]
    assert load_settings(tmp_path / "settings.json")[0].expand == new


def test_invalid_shortcut_is_rejected_and_nothing_changes(smodel, tmp_path):
    assert smodel.set_shortcut("expand", DEFAULT_SETTINGS.cheatsheet)
    assert smodel.settings == DEFAULT_SETTINGS and smodel.applied == []
    assert not (tmp_path / "settings.json").exists()


def test_reset_shortcuts(smodel):
    smodel.set_shortcut("expand", Shortcut(17, CMD | CONTROL, "T"))
    smodel.reset_shortcuts()
    assert smodel.settings == DEFAULT_SETTINGS and smodel.applied[-1] == DEFAULT_SETTINGS


def test_restore_decorators_reports_the_backup(smodel, tmp_path):
    message = smodel.restore_decorators()
    assert "decorators.backup-" in message and smodel.restored == [1]
    assert len(list(tmp_path.glob("decorators.backup-*.json"))) == 1
