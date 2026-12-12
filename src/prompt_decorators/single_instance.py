"""Allow only one running copy of the menu bar app (source or packaged).

Both copies use the same user folder, so a lock file there tells them apart. The lock is an
flock on an open file: macOS releases it when the process ends, even after a crash, so a
stale lock file never blocks the next start.
"""

from __future__ import annotations

import fcntl
from pathlib import Path
from typing import IO

LOCK_FILE_NAME = "app.lock"


def acquire_lock(user_dir: Path) -> IO[str] | None:
    """Lock the app for this process; keep the returned file open while the app runs.

    Returns None if another process holds the lock.
    """
    user_dir.mkdir(parents=True, exist_ok=True)
    handle = open(user_dir / LOCK_FILE_NAME, "w")   # noqa: SIM115  (must stay open)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle
