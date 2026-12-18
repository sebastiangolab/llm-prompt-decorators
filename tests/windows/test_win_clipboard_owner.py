"""While the app waits mid-expansion, another app copying must not be held up by us.

After a write our hidden window owns the clipboard. The next app to empty it makes Windows
send that window WM_DESTROYCLIPBOARD, so the app's waits must keep answering sent messages.
"""

import os
import threading
import time

import pytest

from prompt_decorators.windows import win32
from prompt_decorators.windows.clipboard import WinClipboard
from prompt_decorators.windows.message_window import MessageWindow, pumping_sleep

pytestmark = pytest.mark.skipif(os.environ.get("PD_REAL_CLIPBOARD") != "1",
                                reason="uses the real clipboard; set PD_REAL_CLIPBOARD=1")


def test_another_app_can_empty_the_clipboard_while_we_wait():
    window = MessageWindow()
    try:
        WinClipboard(window.hwnd).set_text("ours")       # our window owns the clipboard now
        done = threading.Event()

        def other_app():                                  # what Ctrl+C does in the target app
            if win32.OpenClipboard(None):
                win32.EmptyClipboard()
                win32.CloseClipboard()
            done.set()

        start = time.monotonic()
        threading.Thread(target=other_app, daemon=True).start()
        pumping_sleep(1.0)                                # the expander waiting for the copy
        finished_in_time = done.is_set()
        took = time.monotonic() - start
        pumping_sleep(0.2)
    finally:
        window.destroy()
    assert finished_in_time, f"the other app's EmptyClipboard was still blocked after {took:.2f}s"
