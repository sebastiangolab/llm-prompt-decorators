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
    mode.add_argument("--expand", action="store_true",
                      help="read a prompt from stdin and print it with !tags expanded")
    mode.add_argument("--hotkey", action="store_true",
                      help="run only the global Cmd+Shift+E hotkey (no menu bar)")
    args = parser.parse_args(argv)
    user_dir = user_dir or USER_DATA_DIR

    if args.hotkey:
        return _run_hotkey(user_dir)
    if not args.expand:
        print("Menu bar app arrives in Stage 3; use --expand.", file=sys.stderr)
        return 2

    try:
        config = load_config(ensure_user_file(user_dir))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(expand(sys.stdin.read(), config.instructions(), config.prefix))
    return 0


def _run_hotkey(user_dir: Path) -> int:
    from AppKit import NSApplication, NSApplicationActivationPolicyAccessory, NSBeep
    from PyObjCTools import AppHelper

    from prompt_decorators import permissions
    from prompt_decorators.clipboard_hotkey import (
        Expander, MacClipboard, MacKeyboard, handle_hotkey, register_hotkey,
    )

    expander = Expander(MacClipboard(), MacKeyboard(),
                        lambda: load_config(ensure_user_file(user_dir)))
    if not permissions.is_trusted():
        print("Accessibility permission is missing. Allow the app you run this from "
              "(Terminal, iTerm2, VS Code...) in System Settings > Privacy & Security > "
              "Accessibility, then press the hotkey again.", file=sys.stderr)
        permissions.request_trust()

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    registration = register_hotkey(lambda: handle_hotkey(
        expander, is_trusted=permissions.is_trusted,
        request_trust=permissions.request_trust, beep=NSBeep))
    print("Press Cmd+Shift+E in any text field. Ctrl+C to quit.", file=sys.stderr)
    AppHelper.runConsoleEventLoop(installInterrupt=True)
    del registration
    return 0


if __name__ == "__main__":
    sys.exit(main())
