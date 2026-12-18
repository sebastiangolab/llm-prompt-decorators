"""The Windows keyboard's logic with fake key state: runs on any system."""

from prompt_decorators.expander import Key
from prompt_decorators.windows.foreground import TERMINAL_EXE_NAMES
from prompt_decorators.windows.keyboard import MASK_KEY, WinKeyboard, key_events


class FakeKeys:
    def __init__(self, held=(), release_at=None):
        self.now, self.held, self.release_at, self.sent = 0.0, set(held), release_at, []

    def is_down(self, vk):
        if self.release_at is not None and self.now >= self.release_at:
            self.held.clear()
        return vk in self.held

    def sleep(self, seconds):
        self.now += seconds

    def keyboard(self):
        return WinKeyboard(key_is_down=self.is_down, send=self.sent.append, sleep=self.sleep,
                           clock=lambda: self.now)


def test_key_events_send_ctrl_combinations_and_an_extended_right_arrow():
    assert key_events(Key.SELECT_ALL) == [(0x11, True, False), (0x41, True, False),
                                          (0x41, False, False), (0x11, False, False)]
    assert key_events(Key.COPY)[1] == (0x43, True, False)
    assert key_events(Key.PASTE)[1] == (0x56, True, False)
    assert key_events(Key.DESELECT) == [(0x27, True, True), (0x27, False, True)]


def test_wait_returns_at_once_when_nothing_is_held():
    keys = FakeKeys()
    assert keys.keyboard().wait_for_modifiers_released(1.0) is True
    assert keys.now == 0.0


def test_wait_gives_up_while_shift_is_held():
    keys = FakeKeys(held={0x10})
    assert keys.keyboard().wait_for_modifiers_released(1.0) is False
    assert 1.0 <= keys.now < 1.1 and keys.sent == []


def test_wait_succeeds_once_keys_are_released():
    keys = FakeKeys(held={0x11, 0x10}, release_at=0.3)
    assert keys.keyboard().wait_for_modifiers_released(1.0) is True
    assert keys.now < 0.4


def test_press_sends_one_batch_per_key():
    keys = FakeKeys()
    keys.keyboard().press(Key.COPY)
    assert keys.sent == [key_events(Key.COPY)]


def test_mask_sends_the_unassigned_key():
    keys = FakeKeys()
    keys.keyboard().mask_modifier_release()
    assert MASK_KEY == 0xE8
    assert keys.sent == [[(0xE8, True, False), (0xE8, False, False)]]


def test_terminal_names_are_lower_case_exe_names():
    assert {"windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "wsl.exe",
            "mintty.exe"} <= TERMINAL_EXE_NAMES
    assert all(n == n.lower() and n.endswith(".exe") for n in TERMINAL_EXE_NAMES)
