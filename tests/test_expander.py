import pytest

from prompt_decorators.expander import ExpandResult, Expander, Key, handle_hotkey
from prompt_decorators.config import Config, ConfigError, Decorator

CFG = Config("!", {"short": Decorator("d", "Be short.")})
TEXT = "public.utf8-plain-text"


class FakeSystem:
    """A text field, a clipboard and a clock, driven by fake key presses."""

    def __init__(self, field, clipboard_text, copy_works=True, config_error=False,
                 copy_delay=0.0, clear_first=False, fail_on=None, popup=False,
                 modifiers_released=True, restore_fails=False, write_fails=False):
        self.field = field
        self.modifiers_released = modifiers_released  # False: the user keeps holding the hotkey's keys
        self.restore_fails = restore_fails  # another app holds the clipboard when we restore
        self.write_fails = write_fails      # ... or when we write the expanded text
        self.popup = popup                # an autocomplete popup eats the next key press
        self.selected = False
        self.copy_delay = copy_delay      # app writes the copy this long after Cmd+C
        self.clear_first = clear_first    # app clears the pasteboard before writing the text
        self.fail_on = fail_on            # key whose press raises
        self.pending = []                 # (due_time, action)
        self.restored_at = []
        self.clipboard = [{TEXT: clipboard_text.encode()}]
        self.count = 0
        self.copy_works = copy_works
        self.config_error = config_error
        self.config_loads = 0
        self.now = 0.0
        self.log = []

    # Clipboard protocol
    def _tick(self):
        due = [a for a in self.pending if a[0] <= self.now]
        self.pending = [a for a in self.pending if a[0] > self.now]
        for _, action in due:
            action()

    def change_count(self):
        self._tick()
        return self.count

    def snapshot(self):
        return [dict(item) for item in self.clipboard]

    def restore(self, snap):
        self._tick()                      # anything due has landed by now
        if self.restore_fails:
            raise OSError("clipboard busy")
        self.restored_at.append(self.now)
        self.clipboard = [dict(item) for item in snap]
        self.count += 1

    def get_text(self):
        self._tick()
        for item in self.clipboard:
            if TEXT in item:
                return item[TEXT].decode()
        return None

    def set_text(self, text):
        if self.write_fails:
            raise OSError("clipboard busy")
        self._write(text)

    def _write(self, text):               # what the app's own copy does
        self.clipboard = [{TEXT: text.encode()}]
        self.count += 1

    # Keyboard protocol
    def wait_for_modifiers_released(self, timeout):
        self.log.append("wait")
        return self.modifiers_released

    def press(self, key):
        self.log.append(key)
        if key is self.fail_on:
            raise RuntimeError("key post failed")
        if self.popup:
            self.popup = False            # the press only closes the popup
            return
        if key is Key.SELECT_ALL:
            self.selected = True
        elif key is Key.DESELECT:
            self.selected = False
        if key is Key.COPY and self.copy_works and self.selected:
            field = self.field
            if self.clear_first:
                self.clipboard, self.count = [], self.count + 1
                self.pending.append((self.now + 0.1, lambda: self._write(field)))
            elif self.copy_delay:
                self.pending.append((self.now + self.copy_delay, lambda: self._write(field)))
            else:
                self._write(field)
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

    def expander(self, field_is_empty=lambda: False):
        return Expander(self, self, self.load_config, sleep=self.sleep, clock=lambda: self.now,
                        field_is_empty=field_is_empty)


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
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.SELECT_ALL, Key.COPY, Key.DESELECT]
    assert s.now <= 2.1


def test_retries_once_when_a_popup_eats_the_first_select_all():
    s = FakeSystem(field="!short Q", clipboard_text="old", popup=True)
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.field == "Q\n\nBe short."
    assert s.clipboard_text() == "old"
    assert s.log == ["wait", Key.SELECT_ALL, Key.COPY, Key.SELECT_ALL, Key.COPY, Key.PASTE]


def test_slow_copy_with_retry_cannot_overwrite_the_restored_clipboard():
    s = FakeSystem(field="!short Q", clipboard_text="old", copy_delay=0.6)
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.log.count(Key.COPY) == 2           # the slow first copy triggered the retry
    assert s.restored_at[-1] >= 0.5 + 2.0        # after the retried copy's window closed
    assert s.clipboard_text() == "old"


def test_no_retry_when_the_copy_arrives_in_time():
    s = FakeSystem(field="!short Q", clipboard_text="old", copy_delay=0.2)
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.log.count(Key.COPY) == 1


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


def test_slow_copy_within_timeout_still_expands_and_restores():
    s = FakeSystem(field="!short Q", clipboard_text="old", copy_delay=1.0)
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.field == "Q\n\nBe short."
    assert s.clipboard_text() == "old"


def test_waits_for_text_after_app_clears_pasteboard():
    s = FakeSystem(field="!short Q", clipboard_text="old", clear_first=True)
    assert s.expander().run() is ExpandResult.EXPANDED
    assert s.clipboard_text() == "old"


def test_restore_waits_for_paste_delay():
    s = FakeSystem(field="!short Q", clipboard_text="old")
    s.expander().run()
    assert s.restored_at[-1] >= 0.8


def test_clipboard_restored_when_paste_fails():
    s = FakeSystem(field="!short Q", clipboard_text="old", fail_on=Key.PASTE)
    with pytest.raises(RuntimeError):
        s.expander().run()
    assert s.clipboard_text() == "old"


def test_empty_field_sends_no_keys_so_the_app_cannot_beep_too():
    # Cmd+C with nothing to copy makes native apps beep on their own (twice, with the retry).
    s = FakeSystem(field="", clipboard_text="old")
    assert s.expander(field_is_empty=lambda: True).run() is ExpandResult.NOTHING_COPIED
    assert s.log == [] and s.clipboard_text() == "old"


def test_empty_field_beeps_exactly_once():
    s, beeps = FakeSystem(field="", clipboard_text="old"), []
    handle_hotkey(s.expander(field_is_empty=lambda: True), is_trusted=lambda: True,
                  request_trust=lambda: None, beep=lambda: beeps.append(1))
    assert beeps == [1]


def test_modifiers_still_held_aborts_before_any_key():
    system = FakeSystem("!short Q", "old", modifiers_released=False)
    assert system.expander().run() is ExpandResult.KEYS_HELD
    assert system.log == ["wait"]                       # no key pressed
    assert system.clipboard == [{TEXT: b"old"}]         # clipboard untouched
    assert system.count == 0


def test_keys_held_beeps():
    system = FakeSystem("!short Q", "old", modifiers_released=False)
    beeps = []
    assert handle_hotkey(system.expander(), is_trusted=lambda: True, request_trust=lambda: None,
                         beep=lambda: beeps.append(1)) is ExpandResult.KEYS_HELD
    assert beeps == [1]


def test_busy_clipboard_on_restore_still_deselects_the_field():
    s = FakeSystem(field="Just a question!", clipboard_text="old", restore_fails=True)
    with pytest.raises(OSError):
        s.expander().run()
    assert not s.selected            # the next keystroke must not replace the whole prompt


def test_failed_clipboard_write_deselects_and_restores():
    s = FakeSystem(field="!short Q", clipboard_text="old", write_fails=True)
    with pytest.raises(OSError):
        s.expander().run()
    assert not s.selected and Key.PASTE not in s.log
    assert s.field == "!short Q" and s.clipboard_text() == "old"
