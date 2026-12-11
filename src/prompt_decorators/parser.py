"""Find `!tag` decorators at the start or end of a prompt, remove them and append their instructions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

_TOKEN = re.compile(r"\S+")


def _tag_groups(text: str, known: set[str], prefix: str) -> tuple[list[re.Match[str]], list[re.Match[str]]]:
    """The unbroken runs of known tags at the very start and the very end of the text.

    A tag is a whole whitespace-delimited token: "!short" but not "a!short" or "!short,".
    A tag anywhere else, or past a non-tag token, is ordinary text.
    """
    tag = re.compile(rf"{re.escape(prefix)}([A-Za-z0-9_-]+)")

    def is_tag(token: re.Match[str]) -> bool:
        m = tag.fullmatch(token.group())
        return m is not None and m.group(1).lower() in known

    tokens = list(_TOKEN.finditer(text))
    lead = 0
    while lead < len(tokens) and is_tag(tokens[lead]):
        lead += 1
    trail = len(tokens)
    while trail > lead and is_tag(tokens[trail - 1]):
        trail -= 1
    return tokens[:lead], tokens[trail:]


def _names(tokens: Iterable[re.Match[str]], prefix: str) -> list[str]:
    """Lowercased tag names in order of first appearance, deduplicated."""
    found: list[str] = []
    for token in tokens:
        name = token.group()[len(prefix):].lower()
        if name not in found:
            found.append(name)
    return found


def find_tags(text: str, names: Iterable[str], prefix: str = "!") -> list[str]:
    """Known tag names at the start or end of the text, in order of first appearance, deduplicated."""
    leading, trailing = _tag_groups(text, {n.lower() for n in names}, prefix)
    return _names(leading + trailing, prefix)


def expand(text: str, instructions: Mapping[str, str], prefix: str = "!") -> str:
    """Return the prompt without its leading and trailing tags, followed by their instructions.

    Text with no known tag at its start or end is returned unchanged.
    """
    lookup = {name.lower(): instr for name, instr in instructions.items()}
    leading, trailing = _tag_groups(text, set(lookup), prefix)
    tags = _names(leading + trailing, prefix)
    if not tags:
        return text

    start = leading[-1].end() if leading else 0
    end = trailing[0].start() if trailing else len(text)
    lines = text[start:end].split("\n")
    if leading:
        lines[0] = lines[0].lstrip(" \t")      # the gap after the last leading tag
    # Drop blank lines at the start but keep the first line's indentation (e.g. pasted code).
    while lines and not lines[0].strip():
        lines.pop(0)
    body = "\n".join(lines).rstrip()
    appended = "\n".join(lookup[t] for t in tags)
    return f"{body}\n\n{appended}" if body else appended
