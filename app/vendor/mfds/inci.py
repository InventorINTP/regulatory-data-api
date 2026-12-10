"""INCI input normaliser.

Accepts the shapes buyers actually paste:
  - a list of ingredient names                      ["Water", "Glycerin"]
  - one comma-separated string                      "Water, Glycerin, 1,2-Hexanediol"
  - a newline-separated string (label text copy)    "Water\\nGlycerin\\nNiacinamide"
  - a mix of the above inside a list

Commas that sit between two digits are locants (1,2-Hexanediol, 3,4-Dichloro...)
and are not separators. Commas inside brackets are not separators either, so
"Evernia Prunastri (Oakmoss) Extract" survives whole.
"""
from __future__ import annotations

import re
from typing import Iterable

_MAX_ITEM = 160


def parse_inci(value) -> list[str]:
    """Flatten any accepted input into one de-duplicated ingredient list."""
    out: list[str] = []
    seen: set[str] = set()
    for item in _flatten(value):
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _flatten(value) -> Iterable[str]:
    if value is None:
        return
    if isinstance(value, (list, tuple, set)):
        for v in value:
            yield from _flatten(v)
        return
    if not isinstance(value, str):
        value = str(value)
    for line in value.splitlines():
        for part in _split_commas(line):
            item = _clean(part)
            if item:
                yield item


def _clean(part: str) -> str:
    item = part.replace("\u00a0", " ").strip()
    item = item.strip(" .,;:*•·-–|")
    item = re.sub(r"^\d{1,3}[.)]\s*", "", item)  # "1. Water" style numbering
    item = re.sub(r"\s+", " ", item)
    return item if 1 < len(item) <= _MAX_ITEM else ""


def _split_commas(line: str) -> list[str]:
    parts, buf, depth = [], [], 0
    for i, ch in enumerate(line):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            prev = line[i - 1] if i else ""
            nxt = line[i + 1] if i + 1 < len(line) else ""
            if prev.isdigit() and nxt.isdigit():  # locant: 1,2-Hexanediol
                buf.append(ch)
                continue
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts
