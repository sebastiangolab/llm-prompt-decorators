"""Entry point for the `prompt-decorators` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from prompt_decorators.config import USER_DATA_DIR, ConfigError, ensure_user_file, load_config
from prompt_decorators.parser import expand


def main(argv: list[str] | None = None, *, user_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="prompt-decorators")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="load everything the app needs, build its menu and window, then exit")
    mode.add_argument("--expand", action="store_true",
                      help="read a prompt from stdin and print it with !tags expanded "
                           "(without options the menu bar app starts)")
    args = parser.parse_args(argv)
    user_dir = user_dir or USER_DATA_DIR

    if args.check:
        return _check(user_dir)
    if not args.expand:
        from prompt_decorators import menu_bar  # PyObjC/AppKit only needed for the app
        from prompt_decorators.single_instance import acquire_lock

        lock = acquire_lock(user_dir)
        if lock is None:
            menu_bar.show_already_running()
            return 1
        try:
            return menu_bar.run_app(user_dir)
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
    import quickmachotkey  # noqa: F401  (hotkey bindings; importing registers no hotkey)
    from AppKit import NSApplication

    from prompt_decorators.cheatsheet_window import CheatsheetModel, CheatsheetWindow
    from prompt_decorators.menu_bar import MenuBarApp, install_edit_menu

    try:
        path = ensure_user_file(user_dir)
        count = len(load_config(path).decorators)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    install_edit_menu(NSApplication.sharedApplication())
    MenuBarApp(user_dir, is_trusted=lambda: True).menu_titles()
    CheatsheetWindow(CheatsheetModel(path, None))._build()
    print(f"OK: {count} decorators, menu and cheatsheet built")
    return 0


if __name__ == "__main__":
    sys.exit(main())
