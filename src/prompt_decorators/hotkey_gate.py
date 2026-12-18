"""When the expand hotkey may run, shared by macOS and Windows."""

from __future__ import annotations

import time
from collections.abc import Callable

from prompt_decorators.expander import Expander, handle_hotkey


class HotkeyUnavailable(Exception):
    """A global shortcut could not be registered (another app already uses it)."""


class ExpandGate:
    """Decides whether an expand hotkey press runs the expander.

    Presses made while an expansion blocks the main thread are delivered right after it ends;
    presses within `cooldown` of the last one finishing are dropped instead of replayed.
    """

    def __init__(self, *, own_app_is_active: Callable[[], bool],
                 frontmost_app: Callable[[], str | None], terminals: frozenset[str],
                 is_trusted: Callable[[], bool], request_trust: Callable[[], object],
                 clock: Callable[[], float] = time.monotonic, cooldown: float = 0.3) -> None:
        self._own_app_is_active = own_app_is_active
        self._frontmost_app = frontmost_app
        self._terminals = terminals
        self._is_trusted = is_trusted
        self._request_trust = request_trust
        self._clock = clock
        self._cooldown = cooldown
        self._ignore_until = float("-inf")

    def on_hotkey(self, expander: Expander, beep: Callable[[], None]) -> None:
        if self._clock() < self._ignore_until:
            return   # queued up while the previous expansion ran (rage-clicking)
        if self._own_app_is_active():
            # Our own window is in front: the expander would block the event loop that
            # has to process its synthetic copy, freezing the UI until the timeout.
            beep()
            return
        if self._frontmost_app() in self._terminals:
            # In a terminal select-all takes the whole window (scrollback included).
            beep()
            return
        try:
            handle_hotkey(expander, is_trusted=self._is_trusted,
                          request_trust=self._request_trust, beep=beep)
        finally:
            self._ignore_until = self._clock() + self._cooldown
