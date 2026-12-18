from prompt_decorators.macos.permissions import (
    ACCESSIBILITY_SETTINGS_URL,
    is_trusted,
    open_accessibility_settings,
)


def test_settings_url_matches_spec():
    assert ACCESSIBILITY_SETTINGS_URL == (
        "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")


def test_open_accessibility_settings_runs_open(monkeypatch):
    calls = []
    monkeypatch.setattr("subprocess.run", lambda args, **kw: calls.append(args))
    open_accessibility_settings()
    assert calls == [["open", ACCESSIBILITY_SETTINGS_URL]]


def test_is_trusted_returns_bool():
    assert isinstance(is_trusted(), bool)
