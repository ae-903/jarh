"""Adapter for narrator profiles (criticism evidence), one file per narrator ID.

Three layouts exist in ``narrators/`` and all are read without being changed:

* *structured* plain text – ``Name — Arabic`` / ``Narrator ID:`` / ``Aliases:`` /
  ``Death:`` followed by category headings and entries
  ``N000001-E001 — Critic [— topic]`` with ``Research summary:`` and ``Source:`` lines;
* *prose* Markdown – ``# Name (d. … AH)``, ``## Section`` headings, paragraphs with
  ``[^n]`` references and ``[^n]: …`` footnote definitions;
* *empty* files – a profile that has been opened but not written yet.

A profile is joined to the canonical register by the narrator ID in its file
name.  The scholars named *inside* a profile (critics, authorities, incidental
names) are text only: they are never turned into narrators of the collection.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .inventory import CollectionSpec, collection_files
from .text import collapse_ws, contains_arabic, nfc

FILE_ID_RE = re.compile(r"^(N\d{6})(?:[-_ ].*)?$")
ENTRY_RE = re.compile(r"^(N\d{6})-E(\d+)\s*[—–-]\s*(.+)$")
FIELD_RE = re.compile(r"^(Narrator ID|Aliases|Death|Total entries|Research summary|Quotation|Source(?: \d+)?|"
                      r"Qualification[^:]{0,60}|Note[^:]{0,40}):\s*(.*)$")
DEATH_RE = re.compile(r"[\[(]\s*(d\.[^\])]*)[\])]")
FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.*)$")
FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\]")
LEAD_CRITIC_RE = re.compile(r"^(.{2,90}?)\s*[\[(]d\.\s*[^\])]*[\])]")
# Only unambiguous quotation marks: in some profiles the single mark ‘ transliterates ʿayn.
QUOTE_RE = re.compile(r"[“«]([^”»]{2,400})[”»]")


@dataclass
class ProfileEntry:
    id: str
    section: str
    critic: str | None
    topic: str | None
    text: str
    kind: str                                   # research summary | quotation
    sources: list[str] = field(default_factory=list)
    quotations: list[str] = field(default_factory=list)   # explicit ``Quotation:`` lines
    qualifications: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    line: int = 0

    def to_dict(self) -> dict:
        return {"id": self.id, "section": self.section, "critic": self.critic, "topic": self.topic,
                "text": self.text, "kind": self.kind, "sources": self.sources,
                "quotations": self.quotations, "qualifications": self.qualifications,
                "quoted_phrases": self.quotes, "line": self.line}


@dataclass
class Profile:
    narrator_id: str
    path: str
    layout: str                                 # structured | prose | empty | unrecognised
    heading: str = ""
    name: str = ""
    arabic: str | None = None
    aliases: list[str] = field(default_factory=list)
    death: str | None = None
    declared_entries: int | None = None
    sections: list[str] = field(default_factory=list)
    entries: list[ProfileEntry] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    chars: int = 0

    @property
    def state(self) -> str:
        if self.layout == "empty":
            return "empty"
        return "content" if self.entries else "no-entries"

    def to_dict(self) -> dict:
        return {"id": self.narrator_id, "path": self.path, "layout": self.layout, "heading": self.heading,
                "name": self.name, "arabic": self.arabic, "aliases": self.aliases, "death": self.death,
                "declared_entries": self.declared_entries, "sections": self.sections,
                "entries": [e.to_dict() for e in self.entries], "state": self.state, "chars": self.chars}


def _quotes(text: str) -> list[str]:
    return [collapse_ws(q) for q in QUOTE_RE.findall(text)][:12]


def _clean_heading(text: str) -> tuple[str, str | None]:
    """Split ``# Name (d. 146 AH)`` into the name and the death statement."""
    death = None
    m = DEATH_RE.search(text)
    if m:
        death = collapse_ws(m.group(1))
        text = (text[:m.start()] + text[m.end():]).strip()
    elif re.search(r"[\[(]\s*d\.", text):          # unterminated parenthesis in the heading
        idx = re.search(r"[\[(]\s*d\.", text).start()
        death = collapse_ws(text[idx + 1:])
        text = text[:idx].strip()
    return collapse_ws(text), death


def _parse_structured(lines: list[str], prof: Profile) -> None:
    first = lines[0]
    parts = re.split(r"\s+[—–]\s+", first, maxsplit=1)
    prof.heading = first
    prof.name = parts[0].strip()
    if len(parts) > 1 and contains_arabic(parts[1]):
        prof.arabic = parts[1].strip()
    section = ""
    entry: ProfileEntry | None = None
    for no, line in enumerate(lines[1:], 2):
        text = line.strip()
        if not text:
            continue
        m = ENTRY_RE.match(text)
        if m:
            bits = [b.strip() for b in re.split(r"\s+[—–]\s+", m.group(3))]
            entry = ProfileEntry(id=f"{m.group(1)}-E{m.group(2)}", section=section, critic=bits[0] or None,
                                 topic=" — ".join(bits[1:]) or None, text="", kind="research summary", line=no)
            if m.group(1) != prof.narrator_id:
                prof.issues.append({"code": "profile-entry-id-mismatch", "severity": "warning",
                                    "message": f"{prof.path} line {no}: entry {entry.id} carries a different narrator ID."})
            prof.entries.append(entry)
            continue
        f = FIELD_RE.match(text)
        if f:
            key, value = f.group(1), f.group(2).strip()
            if key == "Narrator ID":
                if value and value != prof.narrator_id:
                    prof.issues.append({"code": "profile-id-mismatch", "severity": "warning",
                                        "message": f"{prof.path}: the file name says {prof.narrator_id} but the "
                                                   f"'Narrator ID' line says {value}."})
            elif key == "Aliases":
                prof.aliases = [a.strip() for a in re.split(r"\s*[;,،]\s*", value) if a.strip()]
            elif key == "Death":
                prof.death = value or None
            elif key == "Total entries":
                prof.declared_entries = int(value) if value.isdigit() else None
            elif entry is None:
                continue
            elif key == "Research summary":
                entry.text = (entry.text + "\n\n" + value).strip() if entry.text else value
            elif key == "Quotation":
                entry.quotations.append(value)
            elif key.startswith("Source"):
                entry.sources.append(value)
            else:
                entry.qualifications.append(f"{key}: {value}")
            continue
        # Any other non-empty line is a category heading.
        section = text
        if text not in prof.sections:
            prof.sections.append(text)
        entry = None
    for e in prof.entries:
        e.quotes = _quotes(e.text)
        if e.quotations and not e.text:
            e.kind = "quotation"
    if prof.declared_entries is not None and prof.declared_entries != len(prof.entries):
        prof.issues.append({"code": "profile-entry-count", "severity": "info",
                            "message": f"{prof.path}: 'Total entries: {prof.declared_entries}' but "
                                       f"{len(prof.entries)} entries were read."})


def _parse_prose(lines: list[str], prof: Profile) -> None:
    footnotes: dict[str, str] = {}
    blocks: list[tuple[int, str, str]] = []          # (line, section, paragraph)
    section, buf, start = "", [], 0
    last_note: str | None = None

    def flush() -> None:
        nonlocal buf
        if buf:
            blocks.append((start, section, collapse_ws(" ".join(buf))))
            buf = []

    for no, line in enumerate(lines, 1):
        text = line.rstrip()
        stripped = text.strip()
        if stripped.startswith("# ") and not prof.heading:
            flush()
            prof.heading = stripped[2:].strip()
            prof.name, prof.death = _clean_heading(prof.heading)
            last_note = None
            continue
        if stripped.startswith("##"):
            flush()
            section = stripped.lstrip("#").strip()
            if section and section not in prof.sections:
                prof.sections.append(section)
            last_note = None
            continue
        m = FOOTNOTE_DEF_RE.match(stripped)
        if m:
            flush()
            last_note = m.group(1)
            footnotes[last_note] = m.group(2).strip()
            continue
        if not stripped:
            flush()
            last_note = None
            continue
        if last_note is not None:                    # continuation line of a footnote definition
            footnotes[last_note] = collapse_ws(footnotes[last_note] + " " + stripped)
            continue
        if not buf:
            start = no
        buf.append(stripped)
    flush()
    n = 0
    for line_no, sect, para in blocks:
        refs = FOOTNOTE_REF_RE.findall(para)
        body = collapse_ws(FOOTNOTE_REF_RE.sub("", para))
        if not body:
            continue
        n += 1
        lead = LEAD_CRITIC_RE.match(body)
        entry = ProfileEntry(id=f"{prof.narrator_id}-P{n:03d}", section=sect,
                             critic=lead.group(1).strip() if lead else None, topic=None, text=body,
                             kind="research summary", line=line_no, quotes=_quotes(body))
        for ref in refs:
            if ref in footnotes:
                if footnotes[ref] not in entry.sources:
                    entry.sources.append(footnotes[ref])
            else:
                prof.issues.append({"code": "profile-footnote-missing", "severity": "info",
                                    "message": f"{prof.path} line {line_no}: footnote [^{ref}] has no definition."})
        prof.entries.append(entry)


def parse_profile(path: Path, rel: str, narrator_id: str) -> Profile:
    prof = Profile(narrator_id=narrator_id, path=rel, layout="empty")
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        prof.layout = "unrecognised"
        prof.issues.append({"code": "profile-unreadable", "severity": "warning",
                            "message": f"{rel}: the file is not valid UTF-8 text."})
        return prof
    text = nfc(raw).replace("\r\n", "\n")
    prof.chars = len(text.strip())
    lines = text.split("\n")
    content = [ln for ln in lines if ln.strip()]
    if not content:
        return prof
    if content[0].lstrip().startswith("#"):
        prof.layout = "prose"
        _parse_prose(lines, prof)
    elif any(ln.startswith("Narrator ID:") for ln in content[:6]):
        prof.layout = "structured"
        _parse_structured(content, prof)
    else:
        prof.layout = "unrecognised"
        prof.heading = content[0].strip()
        prof.name = prof.heading
        prof.issues.append({"code": "profile-unrecognised-layout", "severity": "warning",
                            "message": f"{rel}: the profile layout is not recognised; its text is not shown."})
    return prof


@dataclass
class ProfileSet:
    profiles: dict[str, Profile] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)
    read_status: dict[str, tuple[str, str]] = field(default_factory=dict)


def load_profiles(repo_root: Path, specs: list[CollectionSpec]) -> ProfileSet:
    out = ProfileSet()
    for spec in specs:
        for path in collection_files(repo_root, spec):
            rel = path.relative_to(repo_root).as_posix()
            if path.name.lower() == "readme.md":
                out.read_status[rel] = ("documentation", "collection description")
                continue
            if path.suffix.lower() not in {".md", ".markdown", ".txt", ""}:
                continue                                  # reported by the inventory as unsupported
            m = FILE_ID_RE.match(path.stem if path.suffix else path.name)
            if not m:
                out.read_status[rel] = ("not-read", "file name does not start with a narrator ID (N000000-…)")
                out.issues.append({"code": "profile-without-id", "severity": "warning", "category": "needs-review",
                                   "path": rel, "message": f"{rel}: profile file names must start with the "
                                                           "narrator's ID (e.g. N000031-name.md); the file was not read."})
                continue
            nid = m.group(1)
            prof = parse_profile(path, rel, nid)
            if not path.suffix:
                prof.issues.append({"code": "profile-missing-extension", "severity": "info",
                                    "message": f"{rel}: the file has no extension (expected .md); it was read anyway."})
            if nid in out.profiles:
                out.issues.append({"code": "profile-duplicate-id", "severity": "error", "category": "data-error",
                                   "path": rel, "ids": [nid],
                                   "message": f"Narrator ID {nid} is used by two profile files "
                                              f"({out.profiles[nid].path} and {rel}). One person = one ID."})
                out.read_status[rel] = ("not-read", f"duplicate narrator ID {nid}")
                continue
            out.profiles[nid] = prof
            detail = {"empty": "empty profile (awaiting research)",
                      "unrecognised": "layout not recognised"}.get(prof.layout,
                                                                   f"{prof.layout} profile, {len(prof.entries)} entr{'y' if len(prof.entries) == 1 else 'ies'}")
            out.read_status[rel] = ("empty" if prof.layout == "empty" else "read", detail)
            for item in prof.issues:
                out.issues.append({"category": "needs-review", "path": rel, "ids": [nid], **item})
    return out
