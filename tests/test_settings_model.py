import pytest

from prompt_decorators.config import ensure_user_file
from prompt_decorators.hotkey_gate import HotkeyUnavailable
from prompt_decorators.keymaps import ALTGR_WARNING, MAC, MOD_ALT, MOD_CONTROL, WINDOWS
from prompt_decorators.settings import (
    CMD, CONTROL, Shortcut, default_settings, load_settings,
)
from prompt_decorators.settings_model import SettingsModel

DEFAULT_SETTINGS = default_settings(MAC)


@pytest.fixture
def smodel(tmp_path):
    applied, restored = [], []
    m = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path),
                      apply=applied.append, on_restored=lambda: restored.append(1), keymap=MAC)
    m.applied, m.restored = applied, restored
    return m


def test_model_starts_with_defaults(smodel):
    assert smodel.settings == DEFAULT_SETTINGS and smodel.error is None


def test_set_shortcut_saves_and_applies(smodel, tmp_path):
    new = Shortcut(17, CMD | CONTROL, "T")
    assert smodel.set_shortcut("expand", new) is None
    assert smodel.settings.expand == new and smodel.applied == [smodel.settings]
    assert load_settings(tmp_path / "settings.json", MAC)[0].expand == new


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


def test_unavailable_hotkey_reverts_and_reports(tmp_path):
    applied, taken = [], Shortcut(17, CMD | CONTROL, "T")

    def apply(settings):
        applied.append(settings)
        if settings.expand == taken:
            raise HotkeyUnavailable("⌃⌘T is already used by another app.")

    m = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path), apply=apply,
                      on_restored=lambda: None, keymap=MAC)
    assert m.set_shortcut("expand", taken) == "⌃⌘T is already used by another app."
    assert [s.expand for s in applied] == [taken, DEFAULT_SETTINGS.expand]
    assert m.settings == DEFAULT_SETTINGS
    assert not (tmp_path / "settings.json").exists()


def test_save_failure_reapplies_old_settings(tmp_path):
    applied, new = [], Shortcut(17, CMD | CONTROL, "T")
    (tmp_path / "settings.json").mkdir()          # cannot be replaced by a file
    m = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path), apply=applied.append,
                      on_restored=lambda: None, keymap=MAC)
    error = m.set_shortcut("expand", new)
    assert error.startswith("Cannot save settings:")
    assert [s.expand for s in applied] == [new, DEFAULT_SETTINGS.expand]
    assert m.settings == DEFAULT_SETTINGS


def test_ctrl_alt_saves_with_a_warning(tmp_path):
    m = SettingsModel(tmp_path / "settings.json", ensure_user_file(tmp_path), apply=lambda s: None,
                      on_restored=lambda: None, keymap=WINDOWS)
    assert m.last_warning is None
    assert m.set_shortcut("cheatsheet", Shortcut(0x45, MOD_CONTROL | MOD_ALT, "E")) is None
    assert m.last_warning == ALTGR_WARNING
    assert m.set_shortcut("cheatsheet", default_settings(WINDOWS).cheatsheet) is None
    assert m.last_warning is None
