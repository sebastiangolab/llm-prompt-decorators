"""Decorator definitions: data model, file locations and JSON read/write."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


def user_data_dir(platform: str = sys.platform, env: Mapping[str, str] = os.environ,
                  home: Path | None = None) -> Path:
    """Where the user's decorators and settings live on this system."""
    home = home or Path.home()
    if platform == "darwin":
        return home / "Library" / "Application Support" / "PromptDecorators"
    if platform == "win32":
        roaming = env.get("APPDATA")
        return (Path(roaming) if roaming else home / "AppData" / "Roaming") / "PromptDecorators"
    return home / ".config" / "prompt-decorators"


def replace_file(src: str | Path, dst: Path, *, platform: str = sys.platform, attempts: int = 5,
                 delay: float = 0.05, sleep: Callable[[float], None] = time.sleep) -> None:
    """os.replace, retried on Windows while an antivirus or indexer briefly holds the file."""
    for attempt in range(1, attempts + 1):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if platform != "win32" or attempt == attempts:
                raise
            sleep(delay)


USER_DATA_DIR = user_data_dir()
USER_FILE_NAME = "decorators.json"
_NAME_RE = re.compile(r"^[a-z0-9_-]+$")


class ConfigError(Exception):
    """A decorators file is missing, unreadable or malformed."""


@dataclass(frozen=True)
class Decorator:
    description: str
    instruction: str


@dataclass(frozen=True)
class Config:
    prefix: str
    decorators: dict[str, Decorator]

    def instructions(self) -> dict[str, str]:
        """Map each decorator name to its instruction, keeping file order."""
        return {name: d.instruction for name, d in self.decorators.items()}


def default_decorators_path() -> Path:
    """The bundled defaults, next to this module (also inside a PyInstaller bundle)."""
    return Path(__file__).parent / "assets" / "decorators.default.json"


def load_config(path: Path) -> Config:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # ValueError covers JSON and UTF-8 decode errors
        raise ConfigError(f"Cannot read decorators file {path}: {exc}") from exc
    try:
        return _parse(data)
    except ValueError as exc:
        raise ConfigError(f"Invalid decorators file {path}: {exc}") from exc


def _parse(data: object) -> Config:
    if not isinstance(data, dict):
        raise ValueError("top level must be a JSON object")
    prefix = data.get("prefix")
    if not isinstance(prefix, str) or not prefix or any(c.isspace() for c in prefix):
        raise ValueError('"prefix" must be a non-empty string without spaces')
    raw = data.get("decorators")
    if not isinstance(raw, dict):
        raise ValueError('"decorators" must be a JSON object')
    decorators: dict[str, Decorator] = {}
    for name, entry in raw.items():
        if not isinstance(entry, dict):
            raise ValueError(f'decorator "{name}" must be a JSON object')
        description = entry.get("description")
        instruction = entry.get("instruction")
        if not isinstance(description, str):
            raise ValueError(f'decorator "{name}" needs a string "description"')
        if not isinstance(instruction, str) or not instruction.strip():
            raise ValueError(f'decorator "{name}" needs a non-empty "instruction"')
        decorators[name] = Decorator(description, instruction)
    return Config(prefix, decorators)


def ensure_user_file(user_dir: Path = USER_DATA_DIR, default_path: Path | None = None) -> Path:
    """Return the user's decorators file, copying the defaults there on first run only."""
    path = user_dir / USER_FILE_NAME
    if not path.exists():
        user_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(default_path or default_decorators_path(), path)
    return path


def restore_defaults(path: Path, default_path: Path | None = None,
                     now: Callable[[], datetime] = datetime.now) -> Path:
    """Back up the user's file next to it, then replace it with the defaults; return the backup."""
    backup = path.with_name(f"decorators.backup-{now():%Y%m%d-%H%M%S}.json")
    shutil.copyfile(path, backup)
    tmp = path.with_name(f".decorators-restore-{os.getpid()}.tmp")
    try:
        shutil.copyfile(default_path or default_decorators_path(), tmp)
        replace_file(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return backup


def save_config(config: Config, path: Path) -> None:
    """Write the config as readable UTF-8 JSON, atomically (temp file + rename)."""
    data = {
        "prefix": config.prefix,
        "decorators": {
            name: {"description": d.description, "instruction": d.instruction}
            for name, d in config.decorators.items()
        },
    }
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def write_text_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line ends via a temp file and a rename: never half-written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        replace_file(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _check_name(config: Config, name: str, *, current: str | None = None) -> str:
    name = name.strip().lower()
    if not _NAME_RE.match(name):
        raise ValueError(
            "Name may only contain lowercase letters, digits, '-' and '_' "
            f"(without the {config.prefix} prefix)."
        )
    if name != current and name in config.decorators:
        raise ValueError(f'A decorator named "{name}" already exists.')
    return name


def _check_instruction(instruction: str) -> str:
    instruction = instruction.strip()
    if not instruction:
        raise ValueError("Instruction must not be empty.")
    return instruction


def _require(config: Config, name: str) -> None:
    if name not in config.decorators:
        raise ValueError(f'There is no decorator named "{name}".')


def add_decorator(config: Config, name: str, description: str, instruction: str) -> Config:
    """Return a new Config with one more decorator; raise ValueError with a readable message."""
    name = _check_name(config, name)
    instruction = _check_instruction(instruction)
    return Config(config.prefix, {**config.decorators, name: Decorator(description.strip(), instruction)})


def update_decorator(config: Config, current: str, *, name: str | None = None,
                     description: str | None = None, instruction: str | None = None) -> Config:
    """Return a new Config with one decorator renamed and/or changed, in the same position."""
    _require(config, current)
    old = config.decorators[current]
    new_name = current if name is None else _check_name(config, name, current=current)
    changed = Decorator(
        old.description if description is None else description.strip(),
        old.instruction if instruction is None else _check_instruction(instruction),
    )
    decorators = {(new_name if key == current else key): (changed if key == current else value)
                  for key, value in config.decorators.items()}
    return Config(config.prefix, decorators)


def remove_decorator(config: Config, name: str) -> Config:
    """Return a new Config without one decorator."""
    _require(config, name)
    return Config(config.prefix, {k: v for k, v in config.decorators.items() if k != name})
