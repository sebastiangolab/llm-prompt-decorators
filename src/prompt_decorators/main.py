"""Entry point for the `prompt-decorators` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from prompt_decorators.config import USER_DATA_DIR, ConfigError, ensure_user_file, load_config
from prompt_decorators.parser import expand


def main(argv: list[str] | None = None, *, user_dir: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="prompt-decorators")
    parser.add_argument("--expand", action="store_true",
                        help="read a prompt from stdin and print it with !tags expanded "
                             "(without this option the menu bar app starts)")
    args = parser.parse_args(argv)
    user_dir = user_dir or USER_DATA_DIR

    if not args.expand:
        from prompt_decorators import menu_bar  # PyObjC/AppKit only needed for the app
        return menu_bar.run_app(user_dir)

    try:
        config = load_config(ensure_user_file(user_dir))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(expand(sys.stdin.read(), config.instructions(), config.prefix))
    return 0


if __name__ == "__main__":
    sys.exit(main())
