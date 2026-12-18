import pytest

from prompt_decorators.expander import ExpandResult
from prompt_decorators.hotkey_gate import ExpandGate

TERMINALS = frozenset({"com.apple.Terminal", "com.googlecode.iterm2", "com.mitchellh.ghostty",
                       "dev.warp.Warp-Stable"})


class _SlowExpander:
    """Each run takes `duration` on the fake clock, like a copy that times out in an empty field."""

    def __init__(self, clock: list[float], duration: float) -> None:
        self.clock, self.duration, self.runs = clock, duration, 0

    def run(self):
        self.runs += 1
        self.clock[0] += self.duration
        return ExpandResult.NOTHING_COPIED


def make_gate(now, *, active=False, front="com.apple.TextEdit", trusted=True, asked=None):
    return ExpandGate(own_app_is_active=lambda: active, frontmost_app=lambda: front,
                      terminals=TERMINALS, is_trusted=lambda: trusted,
                      request_trust=lambda: (asked if asked is not None else []).append(1),
                      clock=lambda: now[0])


def test_ignored_while_own_window_is_active():
    now, beeps = [0.0], []
    expander = _SlowExpander(now, 0.0)
    make_gate(now, active=True).on_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 0 and beeps == [1]


def test_presses_queued_during_an_expansion_are_dropped():
    now = [100.0]
    gate, expander, beeps = make_gate(now), _SlowExpander(now, 2.0), []
    for _ in range(5):   # rage-clicking: the queued presses arrive right after the first run
        gate.on_hotkey(expander, beep=lambda: beeps.append(1))
        now[0] += 0.01
    assert expander.runs == 1 and len(beeps) == 1

    now[0] += 1.0        # a deliberate press later still works
    gate.on_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 2


@pytest.mark.parametrize("front", sorted(TERMINALS))
def test_beeps_in_terminal_apps(front):
    now, beeps = [0.0], []
    expander = _SlowExpander(now, 0.0)
    make_gate(now, front=front).on_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 0 and beeps == [1]


def test_runs_in_other_apps():
    now = [0.0]
    expander = _SlowExpander(now, 0.0)
    make_gate(now).on_hotkey(expander, beep=lambda: None)
    assert expander.runs == 1


def test_untrusted_requests_permission_beeps_and_does_not_run():
    now, beeps, asked = [0.0], [], []
    expander = _SlowExpander(now, 0.0)
    make_gate(now, trusted=False, asked=asked).on_hotkey(expander, beep=lambda: beeps.append(1))
    assert expander.runs == 0 and beeps == [1] and asked == [1]
