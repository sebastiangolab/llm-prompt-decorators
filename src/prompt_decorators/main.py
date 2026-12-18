"""Entry point for the `prompt-decorators` command."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from types import ModuleType

from prompt_decorators.config import USER_DATA_DIR, ConfigError, ensure_user_file, load_config
from prompt_decorators.parser import expand

UNSUPPORTED = "Prompt Decorators runs on macOS and Windows. On other systems use --expand."


def _platform_ui(platform: str = sys.platform) -> ModuleType | None:
    """The app for this system: run_app(user_dir), show_already_running(), check(user_dir, path)."""
    if platform == "darwin":
        from prompt_decorators.macos import menu_bar   # PyObjC/AppKit only needed for the app
        return menu_bar
    if platform == "win32":
        from prompt_decorators.windows import tray     # PySide6 + Win32 only needed for the app
        return tray
    return None


def _ensure_streams(user_dir: Path) -> None:
    """A windowed Windows build has no stdout/stderr: discard output, keep errors in app.log.

    The log is appended to (a second copy must not wipe the running copy's log) and written
    line by line, so it can be read while the app runs.
    """
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")   # noqa: SIM115  (lives as long as the app)
    if sys.stderr is None:
        user_dir.mkdir(parents=True, exist_ok=True)
        sys.stderr = open(user_dir / "app.log", "a", encoding="utf-8", buffering=1)   # noqa: SIM115


def main(argv: list[str] | None = None, *, user_dir: Path | None = None) -> int:
    user_dir = user_dir or USER_DATA_DIR
    _ensure_streams(user_dir)
    parser = argparse.ArgumentParser(prog="prompt-decorators")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="load everything the app needs, build its menu and window, then exit")
    mode.add_argument("--expand", action="store_true",
                      help="read a prompt from stdin and print it with !tags expanded "
                           "(without options the app starts)")
    args = parser.parse_args(argv)

    if args.check:
        return _check(user_dir)
    if not args.expand:
        ui = _platform_ui()
        if ui is None:
            print(UNSUPPORTED, file=sys.stderr)
            return 2
        from prompt_decorators.single_instance import acquire_lock

        lock = acquire_lock(user_dir)
        if lock is None:
            ui.show_already_running()
            return 1
        try:
            return ui.run_app(user_dir)
        finally:
            lock.close()

    try:
        config = load_config(ensure_user_file(user_dir))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(expand(sys.stdin.read(), config.instructions(), config.prefix))
    return 0


def _check(user_dir: Path) -> int:
    """Smoke test for packaged builds: catches missing modules/assets without showing UI."""
    ui = _platform_ui()
    if ui is None:
        print(UNSUPPORTED, file=sys.stderr)
        return 2
    try:
        path = ensure_user_file(user_dir)
        count = len(load_config(path).decorators)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"OK: {count} decorators, {ui.check(user_dir, path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
