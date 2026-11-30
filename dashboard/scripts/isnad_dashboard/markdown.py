"""Minimal, dependency-free Markdown structure helpers.

Only what the narration files actually use is supported: ATX headings
(``#`` … ``######``), bullet/numbered list items and ``**Key:** value`` fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import nfc, strip_markdown

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FIELD_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?\*\*([^*]{1,120}?)\s*:\s*\*\*\s*:?\s*(.*)$")
FIELD_RE_ALT = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?\*\*([^*]{1,120}?)\*\*\s*:\s*(.*)$")


@dataclass
class Section:
    level: int                      # 0 for the virtual document root
    title: str
    start: int                      # 1-based line number of the heading (0 for root)
    lines: list[tuple[int, str]] = field(default_factory=list)   # (line_no, text) own body
    children: list["Section"] = field(default_factory=list)
    parent: "Section | None" = field(default=None, repr=False)

    @property
    def title_lower(self) -> str:
        return self.title.lower()

    def ancestors(self) -> list["Section"]:
        out = []
        node = self.parent
        while node is not None and node.level > 0:
            out.append(node)
            node = node.parent
        return out

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def all_lines(self) -> list[tuple[int, str]]:
        """Own lines plus all descendant lines, in document order."""
        out = list(self.lines)
        for child in self.children:
            out.append((child.start, "#" * child.level + " " + child.title))
            out.extend(child.all_lines())
        out.sort(key=lambda item: item[0])
        return out


def parse_sections(text: str) -> Section:
    """Build a heading tree.  Body lines belong to the nearest preceding heading."""
    root = Section(level=0, title="", start=0)
    stack = [root]
    in_fence = False
    for idx, raw in enumerate(nfc(text).splitlines(), start=1):
        line = raw.rstrip("\n")
        if line.strip().startswith("```"):
            in_fence = not in_fence
        match = None if in_fence else HEADING_RE.match(line)
        if match:
            level = len(match.group(1))
            title = strip_markdown(match.group(2))
            while stack and stack[-1].level >= level:
                stack.pop()
            parent = stack[-1]
            sec = Section(level=level, title=title, start=idx, parent=parent)
            parent.children.append(sec)
            stack.append(sec)
        else:
            stack[-1].lines.append((idx, line))
    return root


FIELD_RE_PLAIN = re.compile(r"^\s*[-*+]\s+([A-Z][A-Za-z' ()/-]{1,60}?):\s+(\S.*)$")


def extract_fields(lines: list[tuple[int, str]], plain: bool = False) -> list[tuple[str, str, int]]:
    """Return ``(key, value, line_no)`` for every ``**Key:** value`` line.

    With ``plain=True`` unformatted bullet fields (``- Key: value``) are accepted too.
    """
    out = []
    for line_no, line in lines:
        match = FIELD_RE.match(line) or FIELD_RE_ALT.match(line) or (FIELD_RE_PLAIN.match(line) if plain else None)
        if not match:
            continue
        key = strip_markdown(match.group(1)).strip().rstrip(":").strip()
        value = strip_markdown(match.group(2)).strip()
        if key and value:
            out.append((key, value, line_no))
    return out


def first_heading(root: Section) -> str | None:
    for sec in root.walk():
        if sec.level >= 1:
            return sec.title
    return None
