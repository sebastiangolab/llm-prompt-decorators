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
                        help="read a prompt from stdin and print it with !tags expanded")
    args = parser.parse_args(argv)

    if not args.expand:
        print("Menu bar app arrives in Stage 3; use --expand.", file=sys.stderr)
        return 2

    try:
        config = load_config(ensure_user_file(user_dir or USER_DATA_DIR))
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(expand(sys.stdin.read(), config.instructions(), config.prefix))
    return 0


if __name__ == "__main__":
    sys.exit(main())
