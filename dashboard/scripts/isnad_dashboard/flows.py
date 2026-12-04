"""Parsing of "Isnad Flow" lines into linear transmission routes.

A flow line lists transmitters in recorded order (compiler first, earliest
authority last), separated by arrows.  Both arrow glyphs (→ and ←) separate
elements; the *logical* order is always the textual order.

Supported notation found in the repository:

* ``A / B`` at one level – coupled narrators (parallel branch, both transmit the
  same report).  The files state explicitly that "a slash at one level indicates
  a parallel branch, not a sequential hearing".
* ``A and B`` inside one element – the same coupling written in prose.
* ``[A → B → C] / [D → E → F]`` – bracketed parallel sub-chains that converge.
* ``[Unspecified upper chain]`` – a placeholder for omitted transmitters (gap).
* ``Name [expansion]`` – an editorial expansion of a recorded name.
* ``Name (alias)`` / ``Name (note)`` – an alternative name or an editorial note.

Every combination produced by expanding coupled narrators is an explicitly
attested route (each coupled narrator is stated to transmit from the same
teacher to the same student).  Lines with more than one junction are flagged for
review in the audit.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

from .text import collapse_ws, contains_arabic, is_mainly_arabic, nfc

ARROWS = "→←⟶⟵➝➔"
ARROW_RE = re.compile("[" + ARROWS + "]")

# Words marking a placeholder for omitted / unnamed links.
GAP_RE = re.compile(
    r"\b(unspecified|abbreviated|omitted|not reproduced|not named|upper chain|"
    r"intermediate chain|cited source|intervening|not supplied|elided)\b",
    re.IGNORECASE,
)
# Words marking a single unnamed (mubham) transmitter.
ANON_RE = re.compile(
    r"\b(unnamed|unidentified|unknown|anonymous|someone|a man|another person|"
    r"a person|a shaykh|some people|some of|his (?:paternal |maternal )?"
    r"(?:uncle|father|mother|grandfather|brother|son)|her (?:father|mother|brother))\b",
    re.IGNORECASE,
)
# Words that mark a parenthetical as an editorial note rather than an alias.
NOTE_RE = re.compile(
    r"\b(citation|cited|cites|father|mother|uncle|brother|son|compiler|context|"
    r"preceding|only|via|through|attributed|letter|see|i\.e|mursal|omitted|"
    r"reconstructed|editorial|collector|author|transmitter|d\.|ah|ce|"
    r"not|unnamed|unidentified|witness|probably|possibly|perhaps|identified)\b",
    re.IGNORECASE,
)
CITATION_RE = re.compile(r"\b(citation|cited|cites|quoting|quoted)\b", re.IGNORECASE)
ARABIC_CITATION_RE = re.compile(r"(نقل|عزو|تعليق)")
NAME_START_RE = re.compile(r"^(?:[ʿʾ'‘’]?[A-ZÀ-ÞḀ-Ỿ]|[ʿʾ]?[A-ZĀĪŪḤṢḌṬẒ])")
LOWER_START_RE = re.compile(r"^[a-zß-ÿāīū]")
NAME_PREFIX_LOWER_RE = re.compile(r"^(al-|ibn |bint |abū |abu |umm |ʿ|ʾ)", re.IGNORECASE)


@dataclass
class Element:
    """One position in a linear route (one transmitter, placeholder or note)."""

    raw: str                        # text as recorded (markdown removed)
    kind: str                       # narrator | anonymous | gap | descriptor
    name: str                       # recorded name form (brackets/parentheticals removed)
    expanded: str | None = None     # editorial expansion written in brackets
    aliases: list[str] = field(default_factory=list)   # names given in parentheses
    notes: list[str] = field(default_factory=list)     # parenthetical notes
    citation: bool = False          # parenthetical marks a citation (no direct hearing)
    explicit_id: str | None = None  # canonical narrator ID written in the file, e.g. "(N000001)"

    def to_dict(self) -> dict:
        return {
            "raw": self.raw, "kind": self.kind, "name": self.name,
            "expanded": self.expanded, "aliases": self.aliases,
            "notes": self.notes, "citation": self.citation,
        }


@dataclass
class ExpandedRoute:
    elements: list[str]             # raw element texts in order
    branch: list[str]               # human-readable description of chosen branches
    junctions: int                  # number of junction levels in the source line


# --------------------------------------------------------------------------- #
# Line grammar
# --------------------------------------------------------------------------- #

def _bracket_spans(text: str) -> list[tuple[int, int]]:
    """Spans of top-level [...] groups (inclusive start, exclusive end)."""
    spans, depth, start = [], 0, None
    for i, ch in enumerate(text):
        if ch == "[":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "]" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                spans.append((start, i + 1))
                start = None
    return spans


def _split_top(text: str, sep_re: re.Pattern, protect_all_brackets: bool) -> list[str]:
    """Split ``text`` on ``sep_re`` matches that are not inside protected brackets."""
    spans = _bracket_spans(text)
    if not protect_all_brackets:
        spans = [s for s in spans if ARROW_RE.search(text[s[0]:s[1]])]
    parts, last = [], 0
    for match in sep_re.finditer(text):
        if any(a <= match.start() < b for a, b in spans):
            continue
        parts.append(text[last:match.start()])
        last = match.end()
    parts.append(text[last:])
    return [p.strip() for p in parts]


SLASH_RE = re.compile(r"\s/\s|(?<=\])\s*/\s*(?=\[)")
AND_RE = re.compile(r"\s(?:and|&)\s")


def split_coupled(text: str) -> list[str]:
    """Split one element on coupled-narrator separators (``/`` or prose ``and``)."""
    parts = [p for p in _split_top(text, SLASH_RE, protect_all_brackets=True) if p]
    out: list[str] = []
    for part in parts:
        if contains_arabic(part) and is_mainly_arabic(part):
            out.append(part)
            continue
        stripped = part.strip()
        # Prose descriptions ("reported conversation involving X and Y") are not split.
        if LOWER_START_RE.match(stripped) and not NAME_PREFIX_LOWER_RE.match(stripped):
            out.append(part)
            continue
        sub = [p for p in _split_top(part, AND_RE, protect_all_brackets=True) if p]
        if len(sub) > 1 and all(_looks_like_name_or_anon(s) for s in sub):
            out.extend(sub)
        else:
            out.append(part)
    return out or [text]


def _looks_like_name_or_anon(text: str) -> bool:
    text = text.strip()
    return bool(NAME_START_RE.match(text) or ANON_RE.search(text) or NAME_PREFIX_LOWER_RE.match(text))


def parse_flow_line(text: str):
    """Parse a flow line into a nested structure ``[level, ...]``.

    Each level is a list of alternatives; each alternative is either a string
    (an element) or a nested sequence (list of levels).
    """
    text = collapse_ws(nfc(text).replace("**", ""))
    levels = []
    for segment in _split_top(text, ARROW_RE, protect_all_brackets=False):
        if not segment:
            continue
        alts = []
        for alt in _split_top(segment, SLASH_RE, protect_all_brackets=False):
            alt = alt.strip()
            if not alt:
                continue
            if alt.startswith("[") and alt.endswith("]") and ARROW_RE.search(alt):
                alts.append(parse_flow_line(alt[1:-1]))
            else:
                alts.extend(split_coupled(alt))
        if alts:
            levels.append(alts)
    return levels


def _expand(levels) -> list[tuple[list[str], list[str], int]]:
    results = [([], [], 0)]
    for depth, alts in enumerate(levels):
        options = []
        for a_idx, alt in enumerate(alts):
            if isinstance(alt, list):
                for elems, branch, junc in _expand(alt):
                    label = [f"level {depth + 1}: branch {a_idx + 1} of {len(alts)}"] if len(alts) > 1 else []
                    options.append((elems, label + branch, junc))
            else:
                label = [f"level {depth + 1}: {alt} ({a_idx + 1} of {len(alts)})"] if len(alts) > 1 else []
                options.append(([alt], label, 0))
        level_junction = 1 if len(alts) > 1 else 0
        new_results = []
        for (e1, b1, j1), (e2, b2, j2) in itertools.product(results, options):
            new_results.append((e1 + e2, b1 + b2, j1 + j2))
        results = [(e, b, j) for e, b, j in new_results]
        if level_junction:
            results = [(e, b, j + 1) for e, b, j in results]
    return results


def count_junctions(levels) -> int:
    total = 0
    for alts in levels:
        if len(alts) > 1:
            total += 1
        for alt in alts:
            if isinstance(alt, list):
                total += count_junctions(alt)
    return total


def expand_flow_line(text: str) -> list[ExpandedRoute]:
    levels = parse_flow_line(text)
    junctions = count_junctions(levels)
    routes = []
    for elems, branch, _ in _expand(levels):
        routes.append(ExpandedRoute(elements=elems, branch=branch, junctions=junctions))
    return routes


# --------------------------------------------------------------------------- #
# Element classification
# --------------------------------------------------------------------------- #

PAREN_RE = re.compile(r"\(([^()]*)\)")
INNER_BRACKET_RE = re.compile(r"\[([^\[\]]*)\]")
# A canonical narrator ID written next to a name: "(N000001)", "[N000001]" or "{N000001}".
# The bracket must contain nothing but the ID, so ordinary notes are never affected.
EXPLICIT_ID_RE = re.compile(r"[\(\[\{]\s*(N\d{6})\s*[\)\]\}]")


def extract_explicit_id(text: str) -> tuple[str, str | None]:
    """Remove an explicit narrator-ID token from ``text``; return (text, id)."""
    found = EXPLICIT_ID_RE.findall(text)
    if not found:
        return text, None
    return collapse_ws(EXPLICIT_ID_RE.sub(" ", text)), found[0]


def classify_element(text: str) -> Element:
    raw = collapse_ws(nfc(text).replace("**", "")).strip(" ,;:")
    body, explicit_id = extract_explicit_id(raw)
    body = body.strip(" ,;:")
    stripped = body.strip()

    # Whole element in square brackets: a placeholder for omitted transmitters.
    if stripped.startswith("[") and stripped.endswith("]") and "[" not in stripped[1:-1]:
        inner = stripped[1:-1].strip()
        return Element(raw=raw, kind="gap", name=inner or "omitted link")

    notes: list[str] = []
    aliases: list[str] = []
    citation = False
    for match in PAREN_RE.finditer(body):
        inner = collapse_ws(match.group(1))
        if not inner:
            continue
        if contains_arabic(inner) and is_mainly_arabic(inner):
            notes.append(inner)
            if ARABIC_CITATION_RE.search(inner):
                citation = True
            continue
        if CITATION_RE.search(inner):
            citation = True
        if NOTE_RE.search(inner) or not NAME_START_RE.match(inner):
            notes.append(inner)
        else:
            aliases.append(inner)
    body = collapse_ws(PAREN_RE.sub(" ", body))

    expanded = None
    if INNER_BRACKET_RE.search(body):
        expanded = collapse_ws(INNER_BRACKET_RE.sub(lambda m: " " + m.group(1) + " ", body))
        body = collapse_ws(INNER_BRACKET_RE.sub(" ", body))
    # An unbalanced bracket is kept as text; the record parser reports it.
    body = body.strip(" ,;:")

    if GAP_RE.search(raw) and not NAME_START_RE.match(body or ""):
        kind = "gap"
    elif GAP_RE.search(raw) and len(body.split()) > 4:
        kind = "gap"
    elif ANON_RE.search(body) and len(body.split()) <= 6:
        kind = "anonymous"
    elif not contains_arabic(body) and LOWER_START_RE.match(body) and not NAME_PREFIX_LOWER_RE.match(body):
        kind = "descriptor"
    elif not body:
        kind = "gap"
    else:
        kind = "narrator"
    return Element(raw=raw, kind=kind, name=body or raw, expanded=expanded,
                   aliases=aliases, notes=notes, citation=citation, explicit_id=explicit_id)


def arabic_element_name(text: str) -> str:
    """Arabic name with parenthetical notes and brackets removed."""
    body = collapse_ws(nfc(text).replace("**", ""))
    body = PAREN_RE.sub(" ", body)
    body = body.replace("[", " ").replace("]", " ")
    return collapse_ws(body).strip(" ،,;:")
