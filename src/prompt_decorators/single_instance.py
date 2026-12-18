"""Allow only one running copy of the app (source or packaged).

Both copies use the same user folder, so a lock file there tells them apart. The lock is
held on an open file (flock on macOS, msvcrt.locking on Windows): the system releases it
when the process ends, even after a crash, so a stale lock file never blocks the next start.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import IO

LOCK_FILE_NAME = "app.lock"


def acquire_lock(user_dir: Path) -> IO[str] | None:
    """Lock the app for this process; keep the returned file open while the app runs.

    Returns None if another process holds the lock.
    """
    user_dir.mkdir(parents=True, exist_ok=True)
    path = user_dir / LOCK_FILE_NAME
    if sys.platform == "win32":
        import msvcrt

        handle = open(path, "a")   # noqa: SIM115  (must stay open; "a" never truncates)
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            handle.close()
            return None
        return handle

    import fcntl

    handle = open(path, "w")   # noqa: SIM115  (must stay open)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle
