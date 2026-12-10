import pytest

from prompt_decorators.clipboard_hotkey import ExpandResult, Expander, Key, handle_hotkey
from prompt_decorators.config import Config, ConfigError, Decorator

CFG = Config("!", {"short": Decorator("d", "Be short.")})
TEXT = "public.utf8-plain-text"


class FakeSystem:
    """A text field, a clipboard and a clock, driven by fake key presses."""

    def __init__(self, field, clipboard_text, copy_works=True, config_error=False):
        self.field = field
        self.clipboard = [{TEXT: clipboard_text.encode()}]
        self.count = 0
        self.copy_works = copy_works
        self.config_error = config_error
        self.config_loads = 0
        self.now = 0.0
        self.log = []

    # Clipboard protocol
    def change_count(self):
        return self.count

    def snapshot(self):
        return [dict(item) for item in self.clipboard]

    def restore(self, snap):
        self.clipboard = [dict(item) for item in snap]
        self.count += 1

    def get_text(self):
        for item in self.clipboard:
            if TEXT in item:
                return item[TEXT].decode()
        return None

    def set_text(self, text):
        self.clipboard = [{TEXT: text.encode()}]
        self.count += 1

    # Keyboard protocol
    def wait_for_modifiers_released(self, timeout):
        self.log.append("wait")

    def press(self, key):
        self.log.append(key)
        if key is Key.COPY and self.copy_works:
            self.set_text(self.field)
        elif key is Key.PASTE:
            self.field = self.get_text()

    # helpers
    def clipboard_text(self):
        return self.get_text()

    def load_config(self):
        self.config_loads += 1
        if self.config_error:
            raise ConfigError("Invalid decorators file decorators.json: broken")
        return CFG

    def sleep(self, seconds):
        self.now += seconds

    def expander(self):
        return Expander(self, self, self.load_config, sleep=self.sleep, clock=lambda: self.now)


def test_expands_field_and_restores_clipboard():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.field == "Q\n\nBe short."
    assert s.clipboard_text() == "old"
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.PASTE]


def test_no_tags_leaves_field_restores_clipboard_and_deselects():
    s = FakeSystem(field="Just a question!", clipboard_text="old")
    assert s.expander().run() is ExpandResult.NO_TAGS
    assert s.field == "Just a question!"
    assert s.clipboard_text() == "old"
    assert s.log[-1] is Key.DESELECT and Key.PASTE not in s.log


def test_nothing_copied_times_out_without_paste():
    s = FakeSystem(field="", clipboard_text="old", copy_works=False)
    assert s.expander().run() is ExpandResult.NOTHING_COPIED
    assert s.clipboard_text() == "old"
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.DESELECT]
    assert s.now <= 0.6


def test_config_error_raised_before_any_key():
    s = FakeSystem(field="!short Q", clipboard_text="old", config_error=True)
    with pytest.raises(ConfigError):
        s.expander().run()
    assert s.log == []


def test_config_is_reloaded_on_every_run():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    e = s.expander()
    e.run()
    e.run()
    assert s.config_loads == 2


def test_untrusted_requests_permission_and_does_not_run():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    asked, beeps = [], []
    assert handle_hotkey(s.expander(), is_trusted=lambda: False,
                         request_trust=lambda: asked.append(1), beep=lambda: beeps.append(1)) is None
    assert asked == [1] and beeps == [1] and s.log == []


def test_trust_is_checked_on_every_press():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    trusted = iter([False, True])
    kw = dict(is_trusted=lambda: next(trusted), request_trust=lambda: None, beep=lambda: None)
    e = s.expander()
    assert handle_hotkey(e, **kw) is None
    assert handle_hotkey(e, **kw) is ExpandResult.EXPANDED


def test_config_error_beeps_and_reports(capsys):
    s = FakeSystem(field="!short Q", clipboard_text="old", config_error=True)
    beeps = []
    assert handle_hotkey(s.expander(), is_trusted=lambda: True,
                         request_trust=lambda: None, beep=lambda: beeps.append(1)) is None
    assert beeps == [1] and "decorators" in capsys.readouterr().err


def test_nothing_copied_beeps():
    s = FakeSystem(field="", clipboard_text="old", copy_works=False)
    beeps = []
    handle_hotkey(s.expander(), is_trusted=lambda: True, request_trust=lambda: None,
                  beep=lambda: beeps.append(1))
    assert beeps == [1]
