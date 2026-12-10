"""Find `!tag` decorators in a prompt, remove them and append their instructions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

_HORIZONTAL_WS = " \t"


def _tag_pattern(prefix: str) -> re.Pattern[str]:
    # A tag is a whole whitespace-delimited token: "!short" but not "a!short" or "!short,".
    return re.compile(rf"(?<!\S){re.escape(prefix)}([A-Za-z0-9_-]+)(?!\S)")


def find_tags(text: str, names: Iterable[str], prefix: str = "!") -> list[str]:
    """Known tag names in order of first appearance, deduplicated and lowercased."""
    known = {n.lower() for n in names}
    found: list[str] = []
    for m in _tag_pattern(prefix).finditer(text):
        name = m.group(1).lower()
        if name in known and name not in found:
            found.append(name)
    return found


def _remove_tags_from_line(line: str, pattern: re.Pattern[str], known: set[str]) -> tuple[str, bool]:
    """Remove known tags from one line; return the new line and whether any were removed."""
    matches = [m for m in pattern.finditer(line) if m.group(1).lower() in known]
    # Right to left, so earlier match offsets stay valid while the line shrinks.
    for m in reversed(matches):
        start, end = m.span()
        after = end
        while after < len(line) and line[after] in _HORIZONTAL_WS:
            after += 1
        if after < len(line) and not line[after].isspace():
            line = line[:start] + line[after:]          # more text follows: eat trailing gap
        else:
            before = start
            while before > 0 and line[before - 1] in _HORIZONTAL_WS:
                before -= 1
            line = line[:before] + line[after:]         # last on its line: eat gaps on both sides
    return line, bool(matches)


def expand(text: str, instructions: Mapping[str, str], prefix: str = "!") -> str:
    """Return the prompt without its known tags, followed by their instructions.

    Text containing no known tag is returned unchanged.
    """
    lookup = {name.lower(): instr for name, instr in instructions.items()}
    tags = find_tags(text, lookup, prefix)
    if not tags:
        return text

    pattern = _tag_pattern(prefix)
    known = set(lookup)
    kept: list[str] = []
    for line in text.split("\n"):
        new_line, had_tags = _remove_tags_from_line(line, pattern, known)
        if had_tags and not new_line.strip():
            continue                                    # the line held only tags
        kept.append(new_line)

    # Drop blank lines at the start but keep the first line's indentation (e.g. pasted code).
    while kept and not kept[0].strip():
        kept.pop(0)
    body = "\n".join(kept).rstrip()
    appended = "\n".join(lookup[t] for t in tags)
    return f"{body}\n\n{appended}" if body else appended
