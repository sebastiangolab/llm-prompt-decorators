"""The expansion flow, shared by macOS and Windows: select all, copy, expand !tags, paste,
restore the clipboard. The platform supplies the clipboard and the keyboard."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from enum import Enum
from typing import Protocol

from prompt_decorators.config import Config, ConfigError
from prompt_decorators.parser import expand

# One dict per clipboard item: type name -> raw bytes.
Snapshot = list[dict[str, bytes]]


class Clipboard(Protocol):
    def change_count(self) -> int: ...
    def snapshot(self) -> Snapshot: ...
    def restore(self, snap: Snapshot) -> None: ...
    def get_text(self) -> str | None: ...
    def set_text(self, text: str) -> None: ...


class Key(Enum):
    SELECT_ALL = "select_all"
    COPY = "copy"
    PASTE = "paste"
    DESELECT = "deselect"


class Keyboard(Protocol):
    def wait_for_modifiers_released(self, timeout: float) -> bool: ...
    def press(self, key: Key) -> None: ...


class ExpandResult(Enum):
    EXPANDED = "expanded"
    NO_TAGS = "no_tags"
    NOTHING_COPIED = "nothing_copied"
    KEYS_HELD = "keys_held"          # the hotkey's keys were still held: nothing was sent


class Expander:
    """Runs one expansion in the focused text field. ConfigError propagates before any key is sent."""

    def __init__(
        self,
        clipboard: Clipboard,
        keyboard: Keyboard,
        load_config: Callable[[], Config],
        *,
        copy_timeout: float = 2.0,   # generous: a copy landing after we give up would never be undone
        paste_delay: float = 0.8,    # busy browser/Electron apps read the clipboard late
        retry_after: float = 0.5,    # an open autocomplete popup eats the first select-all
        field_is_empty: Callable[[], bool] = lambda: False,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clipboard = clipboard
        self._keyboard = keyboard
        self._load_config = load_config
        self._copy_timeout = copy_timeout
        self._paste_delay = paste_delay
        self._retry_after = retry_after
        self._field_is_empty = field_is_empty
        self._retried_at: float | None = None
        self._sleep = sleep
        self._clock = clock

    def run(self) -> ExpandResult:
        cfg = self._load_config()
        if self._field_is_empty():
            # Nothing to expand. Sending Cmd+C anyway makes native apps beep on their own.
            return ExpandResult.NOTHING_COPIED
        clip, keys = self._clipboard, self._keyboard
        if not keys.wait_for_modifiers_released(1.0):
            # Windows adds held keys to synthetic ones: Ctrl+A would arrive as Ctrl+Shift+A.
            return ExpandResult.KEYS_HELD

        snap = clip.snapshot()
        before = clip.change_count()
        self._retried_at = None
        keys.press(Key.SELECT_ALL)
        keys.press(Key.COPY)
        changed, text = self._wait_for_copied_text(before)
        # Deselect before restoring: if the restore fails, the user's next keystroke must not
        # replace the whole field.
        if text is None:
            keys.press(Key.DESELECT)
            if changed:
                clip.restore(snap)
            return ExpandResult.NOTHING_COPIED

        result = expand(text, cfg.instructions(), cfg.prefix)
        if result == text:
            keys.press(Key.DESELECT)
            clip.restore(snap)
            return ExpandResult.NO_TAGS

        pasted = False
        try:
            clip.set_text(result)
            keys.press(Key.PASTE)
            pasted = True
            self._sleep(self._paste_delay)  # the target app reads the clipboard asynchronously
        finally:
            if not pasted:
                keys.press(Key.DESELECT)
            self._wait_out_retried_copy()
            clip.restore(snap)
        return ExpandResult.EXPANDED

    def _wait_out_retried_copy(self) -> None:
        """After a retry two copies may be in flight: restore only once the second could have landed."""
        if self._retried_at is not None:
            remaining = self._retried_at + self._copy_timeout - self._clock()
            if remaining > 0:
                self._sleep(remaining)

    def _wait_for_copied_text(self, before: int) -> tuple[bool, str | None]:
        """Poll until the copy has written text. Returns (clipboard changed?, text or None)."""
        start = self._clock()
        deadline = start + self._copy_timeout
        changed = retried = False
        while True:
            if self._clipboard.change_count() != before:
                changed = True
                text = self._clipboard.get_text()
                if text is not None:   # apps clear first, then write: wait for the text itself
                    return True, text
            now = self._clock()
            if now >= deadline:
                return changed, None
            if not changed and not retried and now - start >= self._retry_after:
                # Still untouched: the first keys most likely only closed a popup. Retry
                # only now, so a slow app's copy cannot land late twice.
                retried = True
                self._retried_at = now
                self._keyboard.press(Key.SELECT_ALL)
                self._keyboard.press(Key.COPY)
            self._sleep(0.01)


def handle_hotkey(
    expander: Expander,
    *,
    is_trusted: Callable[[], bool],
    request_trust: Callable[[], object],
    beep: Callable[[], None],
) -> ExpandResult | None:
    """Hotkey callback body: check permission, run the expander, beep on failure. Never raises ConfigError."""
    if not is_trusted():
        request_trust()
        beep()
        return None
    try:
        result = expander.run()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        beep()
        return None
    if result in (ExpandResult.NOTHING_COPIED, ExpandResult.KEYS_HELD):
        beep()
    return result
