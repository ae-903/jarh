"""Adapter for supplementary annotation lists (muʿallaq, munqaṭiʿ, mursal, …).

A supplementary list is a Markdown table whose first column is a Narration ID.
Each row is an *annotation* on an existing documentary record:

* it is joined to the record by Narration ID and never counted as a new report;
* where the row names an edge of the chain ("A → B"), the edge is located in
  the record's routes **by the names themselves** (through the canonical
  register, then by name components), never by a route number – so re-ordering
  or re-numbering routes does not move an annotation;
* a row that names where the chain ends ("Ends at X") is attached to the
  route(s) ending at X;
* any other row is attached to the record as a whole.

An annotation never creates a transmission edge.  A row whose record or edge
cannot be found is kept and reported for review; it is not guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .identity import _forms_for_mention
from .inventory import CollectionSpec, collection_files
from .records import NarrationRecord, Route
from .register import CanonicalRegister
from .text import collapse_ws, contains_latin, content_tokens, nfc, profile_compatible, strict_key

ROW_RE = re.compile(r"^\s*\|(.+)\|\s*$")
SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]*)\)")
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
            "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5, "6th": 6}
ROUTE_HINT_RE = re.compile(r"^\s*(?:its\s+)?(first|second|third|fourth|fifth|sixth|\d(?:st|nd|rd|th))\s+route\b\s*:?\s*",
                           re.IGNORECASE)
ROUTE_HINT_ANY_RE = re.compile(r"\b(first|second|third|fourth|fifth|sixth|\d(?:st|nd|rd|th))\s+route\b", re.IGNORECASE)
RELATION_PREFIX_RE = re.compile(r"^(?:his|her|their)\s+(?:paternal\s+|maternal\s+)?"
                                r"(?:father|mother|son|uncle|brother|grandfather|teacher|shaykh)\s+", re.IGNORECASE)
ENDS_AT_RE = re.compile(r"\bends at\s+(.+?)(?=\s*\(|[,;.]|\s+who\b|\s+which\b|$)", re.IGNORECASE)
PAREN_RE = re.compile(r"\([^()]*\)")
GUILLEMET_RE = re.compile(r"«[^»]*»")

DEFAULT_TYPES = {
    "muallaq": {"label": "Muʿallaq", "effect": "break", "locator": "edge",
                "description": "Cited by a later author who leaves out his own chain to the source."},
    "munqati": {"label": "Munqaṭiʿ", "effect": "break", "locator": "edge",
                "description": "A link is missing inside the chain."},
    "mursal": {"label": "Mursal", "effect": "label", "locator": "terminal",
               "description": "The chain stops at a Successor or a later figure."},
}


@dataclass
class AnnotationTarget:
    occurrence_id: str
    scope: str                       # edge | terminal | route
    from_pos: int | None = None      # collector-side position (None: the citing author is not in the recorded flow)
    to_pos: int | None = None        # source-side position
    match: str = ""                  # names | names-partial | terminal | record
    detail: str = ""


@dataclass
class Annotation:
    id: str
    type: str
    collection: str
    path: str
    line: int
    narration_id: str
    link: str | None
    columns: dict[str, str]
    locator: str
    targets: list[AnnotationTarget] = field(default_factory=list)
    status: str = "record-level"     # located | record-level | unlocated | unknown-narration
    issues: list[str] = field(default_factory=list)
    route_hint: int | None = None

    def to_dict(self, route_keys: dict[str, str]) -> dict:
        return {"id": self.id, "type": self.type, "collection": self.collection, "path": self.path,
                "line": self.line, "narration_id": self.narration_id, "link": self.link,
                "columns": self.columns, "locator": self.locator, "status": self.status,
                "issues": self.issues,
                "targets": [{"route": route_keys.get(t.occurrence_id, t.occurrence_id), "occurrence": t.occurrence_id,
                             "scope": t.scope, "from": t.from_pos, "to": t.to_pos, "match": t.match,
                             "detail": t.detail} for t in self.targets]}


@dataclass
class AnnotationSet:
    annotations: list[Annotation] = field(default_factory=list)
    types: dict[str, dict] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)
    read_status: dict[str, tuple[str, str]] = field(default_factory=dict)
    tables: list[dict] = field(default_factory=list)

    def breaks_for(self, occurrence_id: str) -> list[tuple[int | None, int | None, str]]:
        """Edges of a route on which a 'break' annotation lies: (from_pos, to_pos, annotation id)."""
        out = []
        for ann in self.annotations:
            if self.types.get(ann.type, {}).get("effect") != "break":
                continue
            for t in ann.targets:
                if t.occurrence_id == occurrence_id and t.scope == "edge":
                    out.append((t.from_pos, t.to_pos, ann.id))
        return out


# --------------------------------------------------------------------------- #
# Table reading
# --------------------------------------------------------------------------- #

def _cells(line: str) -> list[str]:
    m = ROW_RE.match(line)
    if not m:
        return []
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", m.group(1))]


def _plain(cell: str) -> str:
    text = LINK_RE.sub(lambda mm: mm.group(1), cell)
    text = re.sub(r"(\*\*|__|\*|`)", "", text)
    return collapse_ws(text)


def read_tables(text: str) -> list[dict]:
    """Markdown tables as ``{"header": [...], "rows": [(line_no, [cells])]}``."""
    lines = nfc(text).replace("\r\n", "\n").split("\n")
    tables, i = [], 0
    while i < len(lines):
        if ROW_RE.match(lines[i]) and i + 1 < len(lines) and SEP_RE.match(lines[i + 1]) and "-" in lines[i + 1]:
            header = _cells(lines[i])
            rows = []
            j = i + 2
            while j < len(lines) and ROW_RE.match(lines[j]):
                rows.append((j + 1, _cells(lines[j])))
                j += 1
            tables.append({"header": header, "rows": rows, "line": i + 1})
            i = j
        else:
            i += 1
    return tables


# --------------------------------------------------------------------------- #
# Locating names in a route
# --------------------------------------------------------------------------- #

def _clean_name(segment: str) -> str | None:
    text = GUILLEMET_RE.sub(" ", segment)
    text = PAREN_RE.sub(" ", text)
    text = collapse_ws(text).strip(" .,:;")
    text = RELATION_PREFIX_RE.sub("", text).strip()
    if not text or not contains_latin(text) or not content_tokens(text):
        return None
    return text


class _Locator:
    def __init__(self, reg: CanonicalRegister | None, canon, compilers: dict[str, str | None]):
        self.reg, self.canon, self.compilers = reg, canon, compilers

    def positions(self, name: str, rec: NarrationRecord, route: Route, descriptors: bool = False) -> list[int]:
        """Positions in ``route`` that the name denotes.

        Order of preference: the person the canonical register gives for this
        name in this record; an identical name form; a structurally compatible
        shorter/longer form of the same name; a short designation (e.g. "Ibn
        Judʿān") all of whose components occur in the recorded name.  With
        ``descriptors`` a name may also be found inside descriptive text that
        closes a route ("reported conversation involving …").
        """
        key = strict_key(name)
        toks = set(content_tokens(name))
        target = None
        if self.reg is not None:
            target = self.reg.scoped_index.get((key, rec.narration_id)) or self.reg.global_index.get(key)
        compiler_field = rec.fields.get("compiler") or self.compilers.get(rec.path)
        by_id, exact, compatible, loose = [], [], [], []
        for m in route.mentions:
            kind = m.element.kind
            if kind == "descriptor":
                if descriptors and toks and toks <= set(content_tokens(m.element.name)):
                    loose.append(m.position)
                continue
            if kind not in {"narrator", "anonymous"}:
                continue
            res = self.canon.resolutions.get((route.occurrence_id, m.position)) if self.canon is not None else None
            if target and res is not None and res.id == target:
                by_id.append(m.position)
                continue
            forms = [f for f, _ in _forms_for_mention(m, compiler_field)]
            if res is not None and res.id and self.reg is not None and res.id in self.reg.identities:
                forms += self.reg.identities[res.id].all_forms()
            if any(strict_key(f) == key for f in forms):
                exact.append(m.position)
            elif any(profile_compatible(name, f) or profile_compatible(f, name) for f in forms):
                compatible.append(m.position)
            elif toks and any(toks <= set(content_tokens(f)) for f in forms):
                loose.append(m.position)
        return sorted(set(by_id or exact or compatible or loose))

    def any_positions(self, names: list[str], rec: NarrationRecord, route: Route, descriptors: bool = False) -> list[int]:
        out: set[int] = set()
        for name in names:
            out.update(self.positions(name, rec, route, descriptors))
        return sorted(out)


def _only_placeholders_between(route: Route, a: int, b: int) -> bool:
    return all(route.mentions[i].element.kind in {"gap", "descriptor"} for i in range(a + 1, b))


def _first_sentence(text: str) -> str:
    """The locator proper: text up to the first sentence end outside brackets/quotes."""
    depth = 0
    for i, ch in enumerate(text):
        if ch in "(«":
            depth += 1
        elif ch in ")»":
            depth = max(0, depth - 1)
        elif ch == "." and depth == 0 and (i + 1 == len(text) or text[i + 1] == " "):
            return text[:i]
    return text


def _alternatives(segment: str) -> list[str]:
    """Names in one side of an edge ("Abū Salama and Yaḥyā" names two coupled narrators)."""
    return [n for n in (_clean_name(part) for part in re.split(r"\s+and\s+", segment)) if n]


def _locate_edges(ann: Annotation, rec: NarrationRecord, loc: _Locator) -> None:
    text = ann.locator
    hint = ROUTE_HINT_RE.match(text)
    if hint:
        ann.route_hint = ORDINALS.get(hint.group(1).lower())
        text = text[hint.end():]
    sentence = _first_sentence(text)
    if "→" not in sentence or not rec.routes:
        ann.status = "record-level"
        why = "the record has no recorded route" if not rec.routes else "the row names no edge; it applies to the record"
        ann.targets = [AnnotationTarget(r.occurrence_id, "route", match="record", detail=why) for r in rec.routes]
        return
    sides = [_alternatives(seg) for seg in sentence.split("→")]
    found_any = False
    for a_names, b_names in zip(sides, sides[1:]):
        a_label, b_label = " / ".join(a_names) or "citing author", " / ".join(b_names) or "source named only in Arabic"
        located = False
        for route in rec.routes:
            pa = loc.any_positions(a_names, rec, route)
            pb = loc.any_positions(b_names, rec, route, descriptors=True)
            cands = [(x, y) for x in pa for y in pb if x < y and _only_placeholders_between(route, x, y)]
            for x, y in cands:
                ann.targets.append(AnnotationTarget(route.occurrence_id, "edge", x, y, "names", f"{a_label} → {b_label}"))
                located = True
            if len(cands) > 1:
                ann.issues.append(f"the edge '{a_label} → {b_label}' matches {len(cands)} places in route "
                                  f"{route.route_no}; all are marked")
        if not located:
            # A citing author is often not part of the recorded flow: the edge then lies before the
            # first recorded transmitter.  A source quoted only in Arabic wording is the element
            # that follows the citing author.
            for route in rec.routes:
                pa = loc.any_positions(a_names, rec, route)
                pb = loc.any_positions(b_names, rec, route, descriptors=True)
                if pb and not pa and all(route.mentions[i].element.kind in {"gap", "descriptor"} for i in range(pb[0])):
                    ann.targets.append(AnnotationTarget(route.occurrence_id, "edge", None, pb[0], "names-partial",
                                                        f"{a_label} (not in the recorded flow) → {b_label}"))
                    located = True
                elif pa and not b_names and pa[-1] + 1 < len(route.mentions):
                    ann.targets.append(AnnotationTarget(route.occurrence_id, "edge", pa[-1], pa[-1] + 1, "names-partial",
                                                        f"{a_label} → ({b_label})"))
                    located = True
                elif not pa and not b_names and route.mentions:
                    ann.targets.append(AnnotationTarget(route.occurrence_id, "edge", None, 0, "names-partial",
                                                        f"{a_label} (not in the recorded flow) → first recorded "
                                                        f"transmitter ({b_label})"))
                    located = True
        if not located:
            ann.issues.append(f"the edge '{a_label} → {b_label}' was not found in any recorded route of "
                              f"{rec.narration_id}")
        found_any = found_any or located
    ann.status = "located" if found_any else "unlocated"
    if not found_any:
        ann.targets = []


def _locate_terminal(ann: Annotation, rec: NarrationRecord, loc: _Locator) -> None:
    text = ann.locator
    hint = ROUTE_HINT_ANY_RE.search(text[:60])
    if hint:
        ann.route_hint = ORDINALS.get(hint.group(1).lower())
    m = ENDS_AT_RE.search(text)
    names = []
    if m:
        names = [n for n in (_clean_name(part) for part in re.split(r"\s+and\s+", m.group(1))) if n]
    if names:
        for route in rec.routes:
            named = [mm for mm in route.mentions if mm.element.kind == "narrator"]
            if not named:
                continue
            last = named[-1].position
            for name in names:
                if last in loc.positions(name, rec, route):
                    trailing = len(route.mentions) - 1 - last
                    ann.targets.append(AnnotationTarget(
                        route.occurrence_id, "terminal", None, last, "terminal",
                        f"the last named transmitter of the recorded route is {name}"
                        + (" (an unnamed or descriptive element follows)" if trailing else "")))
                    break
        if ann.targets:
            ann.status = "located"
            return
        ann.issues.append(f"no recorded route of {rec.narration_id} ends at {' / '.join(names)}; "
                          "the row is attached to the record as a whole")
    ann.status = "record-level"
    ann.targets = [AnnotationTarget(r.occurrence_id, "route", match="record",
                                    detail="applies to the record") for r in rec.routes]


def _check_hint(ann: Annotation, rec: NarrationRecord) -> None:
    """Cross-check an ordinal such as 'Second route' against where the names were found."""
    if ann.route_hint is None or not ann.targets or ann.status != "located":
        return
    statements = sorted({r.statement_index for r in rec.routes})
    if len(statements) == 1:
        # One flow statement expanded into branches (a, b, …): each branch is a route of its own.
        ordinal_of = {r.occurrence_id: i + 1 for i, r in enumerate(rec.routes)}
    else:
        # The record's own numbering ("Route 2") when it has one, otherwise the order of the statements:
        # the same number that the occurrence ID carries.
        ordinal_of = {}
        for r in rec.routes:
            own = re.match(r"\d+", r.route_no)
            ordinal_of[r.occurrence_id] = int(own.group()) if own else statements.index(r.statement_index) + 1
    got = sorted({ordinal_of.get(t.occurrence_id) for t in ann.targets if t.scope in {"edge", "terminal"}})
    if got and ann.route_hint not in got:
        ann.issues.append(f"the list says route {ann.route_hint}, but the names it gives are found in route "
                          f"{', '.join(str(g) for g in got)} of the record as it stands (attached by name)")


def load_annotations(repo_root: Path, specs: list[CollectionSpec], records: list[NarrationRecord],
                     reg: CanonicalRegister | None, canon, compilers: dict[str, str | None] | None = None,
                     type_config: dict | None = None) -> AnnotationSet:
    out = AnnotationSet()
    types = {k: dict(v) for k, v in DEFAULT_TYPES.items()}
    for key, raw in (type_config or {}).items():
        if isinstance(raw, dict):
            types.setdefault(key, {"label": key, "effect": "label", "locator": "record", "description": ""})
            types[key].update({k: v for k, v in raw.items() if k in {"label", "effect", "locator", "description",
                                                                       "locator_column"}})
    by_id: dict[str, NarrationRecord] = {}
    for rec in records:
        by_id.setdefault(rec.narration_id, rec)
    loc = _Locator(reg, canon, compilers or {})
    seen_ids: dict[str, int] = {}
    for spec in specs:
        atype = spec.annotation_type or spec.id
        tdef = types.setdefault(atype, {"label": spec.label or atype, "effect": "label", "locator": "record",
                                        "description": spec.note})
        tdef.setdefault("collections", []).append(spec.id)
        for path in collection_files(repo_root, spec):
            rel = path.relative_to(repo_root).as_posix()
            if path.suffix.lower() not in {".md", ".markdown"}:
                continue                                    # the inventory reports it
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                out.read_status[rel] = ("unsupported", "not valid UTF-8 text")
                continue
            tables = [t for t in read_tables(text) if t["header"] and "narration id" in _plain(t["header"][0]).lower()]
            if not tables:
                status = ("documentation", "collection description") if path.name.lower() == "readme.md" else \
                    ("not-read", "no table with a 'Narration ID' column was found")
                out.read_status[rel] = status
                if status[0] == "not-read":
                    out.issues.append({"code": "annotation-no-table", "severity": "warning", "category": "needs-review",
                                       "path": rel, "message": f"{rel}: no Markdown table with a 'Narration ID' "
                                                               "column was found; nothing was read from this file."})
                continue
            n_rows = 0
            declared = re.search(r"\bTotal:\s*(\d+)", text) or re.search(r"\bThese\s+(\d+)\s+narrations\b", text)
            for table in tables:
                header = [_plain(h) for h in table["header"]]
                loc_col = tdef.get("locator_column")
                loc_idx = next((i for i, h in enumerate(header) if loc_col and h.lower() == str(loc_col).lower()), 1)
                for line_no, cells in table["rows"]:
                    if not cells or not _plain(cells[0]):
                        continue
                    n_rows += 1
                    link = LINK_RE.search(cells[0])
                    nid = _plain(cells[0])
                    columns = {header[i] if i < len(header) else f"column {i + 1}": cells[i]
                               for i in range(1, len(cells))}
                    locator = _plain(cells[loc_idx]) if loc_idx < len(cells) else ""
                    base = f"{atype}:{nid}"
                    seen_ids[base] = seen_ids.get(base, 0) + 1
                    ann = Annotation(id=base if seen_ids[base] == 1 else f"{base}#{seen_ids[base]}", type=atype,
                                     collection=spec.id, path=rel, line=line_no, narration_id=nid,
                                     link=link.group(2) if link else None, columns=columns, locator=locator)
                    rec = by_id.get(nid)
                    if rec is None:
                        ann.status = "unknown-narration"
                        ann.issues.append(f"Narration ID {nid} is not in the collection")
                    elif tdef.get("locator") == "edge":
                        _locate_edges(ann, rec, loc)
                    elif tdef.get("locator") == "terminal":
                        _locate_terminal(ann, rec, loc)
                    else:
                        ann.targets = [AnnotationTarget(r.occurrence_id, "route", match="record",
                                                        detail="applies to the record") for r in rec.routes]
                    if rec is not None:
                        _check_hint(ann, rec)
                    out.annotations.append(ann)
            out.read_status[rel] = ("read", f"{n_rows} annotation row{'' if n_rows == 1 else 's'} ({tdef.get('label', atype)})")
            out.tables.append({"path": rel, "collection": spec.id, "type": atype, "rows": n_rows,
                               "declared": int(declared.group(1)) if declared else None})
            if declared and int(declared.group(1)) != n_rows:
                out.issues.append({"code": "annotation-count-mismatch", "severity": "info", "category": "needs-review",
                                   "path": rel, "message": f"{rel} states {declared.group(1)} narrations but its "
                                                           f"table has {n_rows} rows."})
    for ann in out.annotations:
        base = {"path": ann.path, "line": ann.line, "narration_id": ann.narration_id, "annotation": ann.id}
        if ann.status == "unknown-narration":
            out.issues.append({**base, "code": "annotation-unknown-narration", "severity": "warning",
                               "category": "data-error",
                               "message": f"{ann.path} line {ann.line}: Narration ID {ann.narration_id} is not in the "
                                          "collection; the annotation is not attached to anything."})
        elif ann.status == "unlocated":
            out.issues.append({**base, "code": "annotation-edge-not-located", "severity": "warning",
                               "category": "needs-review",
                               "message": f"{ann.path} line {ann.line} ({ann.narration_id}): " + "; ".join(ann.issues) + "."})
        elif ann.issues:
            out.issues.append({**base, "code": "annotation-needs-review", "severity": "info", "category": "needs-review",
                               "message": f"{ann.path} line {ann.line} ({ann.narration_id}): " + "; ".join(ann.issues) + "."})
    out.types = types
    return out
