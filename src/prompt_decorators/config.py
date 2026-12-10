"""Decorator definitions: data model, file locations and JSON read/write."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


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
    except (OSError, json.JSONDecodeError) as exc:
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
