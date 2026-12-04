"""Parsing of individual narration records (one Markdown file each)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .flows import (ARROW_RE, GAP_RE, Element, arabic_element_name, classify_element,
                    expand_flow_line, split_coupled)
from .markdown import Section, extract_fields, first_heading, parse_sections
from .text import (collapse_ws, content_tokens, contains_arabic, is_mainly_arabic, nfc,
                   profile_compatible, strict_key, strip_markdown, token_overlap, tokens_contained)

ID_PATTERNS = [
    re.compile(r"\*\*Narration ID:\*\*\s*`?([A-Za-z0-9][A-Za-z0-9._-]*)`?"),
    re.compile(r"\*\*ID:\*\*\s*`?([A-Za-z0-9][A-Za-z0-9._-]*)`?"),
    re.compile(r"^\s*Narration ID:\s*`?([A-Za-z0-9][A-Za-z0-9._-]*)`?", re.MULTILINE),
]
ID_FORMAT_RE = re.compile(r"^([A-Z]{2,6})-([A-Za-z0-9][A-Za-z0-9._-]*)$")
LABEL_LINE_RE = re.compile(r"^\s*\*\*([^*]{1,80}?):?\*\*\s*:?\s*$")
INLINE_LABEL_RE = re.compile(r"^\s*\*\*([^*]{1,80}?):\*\*\s*(.+)$")
ROUTE_NO_RE = re.compile(r"\broute\s+(\d+)\b", re.IGNORECASE)
LIST_ITEM_RE = re.compile(r"^\s*(?:(\d+)[.)]|[-*+])\s+(.*)$")
NARRATION_ID_TOKEN_RE = re.compile(r"\b([A-Z]{2,6}-[0-9][A-Za-z0-9-]*)\b")

# Reference-like metadata sections (bullet "**Key:** value" fields are read from these).
REFERENCE_SECTION_RE = re.compile(
    r"(full reference|narration id|source location|reference and alternative|"
    r"^reference$|source details|bibliographic)", re.IGNORECASE)

# Flow-note vocabulary -> occurrence flags.
NOTE_FLAG_RULES = [
    ("reconstructed", re.compile(r"\breconstruct", re.IGNORECASE)),
    ("contextual", re.compile(r"\b(contextual chain|preceding (transmission )?context|intervening material|omitted)\b", re.IGNORECASE)),
    ("not-reproduced", re.compile(r"\b(does not reproduce|not reproduce[sd]?|not supplied|full chain not)\b", re.IGNORECASE)),
    ("cited-route", re.compile(r"\b(cited route|cites?|citation|not a continuous chain)\b", re.IGNORECASE)),
]
BORROWED_RE = re.compile(
    r"(chain is (taken )?from|is from the corresponding|from the corresponding narration|"
    r"reproduced from|taken from|borrowed from|follows the chain of)", re.IGNORECASE)


@dataclass
class ChainListEntry:
    number: int | None
    english: list[str]              # alternatives (coupled narrators)
    arabic: list[str]
    notes: list[str]
    raw: str
    line: int
    composite: bool = False         # entry itself contains an arrow chain
    explicit_ids: list[str] = field(default_factory=list)   # canonical narrator IDs written in the entry
    is_compiler: bool = False
    is_gap: bool = False
    group_label: str | None = None  # e.g. "Transmitter of the compilation"


@dataclass
class ChainList:
    route_key: str | None
    label: str | None
    entries: list[ChainListEntry] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Mention:
    position: int
    element: Element
    arabic: str | None = None
    listed_name: str | None = None          # name given for this position in the chain list
    listed_arabic: str | None = None
    list_evidence: str | None = None        # 'expansion' | 'variant' | 'same' | 'positional'
    role: str = "chain"                     # 'compiler-side' | 'chain'
    listed_id: str | None = None            # canonical narrator ID written in the chain-list entry

    def to_dict(self) -> dict:
        d = self.element.to_dict()
        d.update({
            "position": self.position,
            "arabic": self.arabic,
            "listed_name": self.listed_name,
            "listed_arabic": self.listed_arabic,
            "list_evidence": self.list_evidence,
            "role": self.role,
        })
        return d


@dataclass
class Route:
    """One linear isnād occurrence recorded in a narration file."""

    occurrence_id: str
    route_no: str
    label: str | None
    statement_index: int
    branch: list[str]
    junctions: int
    english_line: str
    arabic_line: str | None
    line_no: int
    mentions: list[Mention]
    flags: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)
    boundary: int | None = None             # leading mentions that are compiler-side
    boundary_basis: str | None = None
    borrowed_from: list[str] = field(default_factory=list)


@dataclass
class NarrationRecord:
    narration_id: str
    path: str                               # repository-relative path
    folder: str                             # folder relative to narrations/
    title: str | None
    id_prefix: str | None
    fields: dict[str, str]
    routes: list[Route]
    chain_lists: list[ChainList]
    flow_notes: list[str]
    commentary_chain_lines: int
    issues: list[dict]
    has_flow_section: bool
    has_matn: bool


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _issue(code: str, severity: str, message: str, line: int | None = None) -> dict:
    return {"code": code, "severity": severity, "message": message, "line": line}


def find_narration_id(text: str) -> tuple[str | None, int | None]:
    for pattern in ID_PATTERNS:
        match = pattern.search(text)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            return match.group(1).strip().rstrip(".,;"), line
    return None, None


def _label_route_key(label: str | None) -> str | None:
    if not label:
        return None
    match = ROUTE_NO_RE.search(label)
    return match.group(1) if match else None


def _label_script(label: str | None) -> str | None:
    if not label:
        return None
    low = label.lower()
    if "arabic" in low or contains_arabic(label):
        return "ar"
    if "english" in low or "translit" in low:
        return "en"
    return None


def _route_context(section: Section) -> str:
    """Identify the enclosing route section (e.g. '## Route 1 — X'), if any."""
    for anc in section.ancestors():
        if ROUTE_NO_RE.search(anc.title):
            return anc.title
    return ""


def _split_arabic_runs(text: str) -> tuple[str, list[str]]:
    """Separate Arabic runs from Latin text in a chain-list entry."""
    runs = re.findall(r"[؀-ۿ][؀-ۿ\s/،,.\-]*", text)
    runs = [collapse_ws(r).strip(" /،,.-") for r in runs]
    runs = [r for r in runs if r]
    latin = re.sub(r"[؀-ۿ][؀-ۿ\s/،,.\-]*", " ", text)
    latin = re.sub(r"\(\s*\)", " ", latin)
    latin = re.sub(r"\s+[—–-]\s*$", "", collapse_ws(latin))
    latin = re.sub(r"^\s*[—–-]\s+", "", latin)
    latin = latin.replace(" — ", " ").replace(" – ", " ")
    return collapse_ws(latin), runs


def _split_bold_entry(raw: str) -> tuple[str, list[str]]:
    """Handle "**AR — EN** — description" and "**AR** — EN — description" entries."""
    match = re.match(r"^\s*\*\*(.+?)\*\*\s*(.*)$", raw)
    if not match:
        return raw, []
    bold, rest = match.group(1), match.group(2).strip()
    rest = re.sub(r"^[—–-]\s*", "", rest)
    notes: list[str] = []
    if re.search(r"[A-Za-z]", bold) and contains_arabic(bold):
        if rest:
            notes.append(strip_markdown(rest))
        return bold, notes
    # Bold part is Arabic only: the English name follows, then optional description.
    parts = re.split(r"\s+[—–]\s+|;\s+", rest, maxsplit=1)
    name_en = parts[0] if parts else ""
    paren = re.match(r"^(.*?)(\s*\(([^()]*)\))?\s*$", name_en)
    if paren and paren.group(3) and re.search(r"\b(compiler|not an additional witness)\b", paren.group(3), re.IGNORECASE):
        notes.append(paren.group(3))
        name_en = paren.group(1)
    if len(parts) > 1:
        notes.append(strip_markdown(parts[1]))
    return f"{bold} — {name_en}", notes


EXPLICIT_ID_TOKEN_RE = re.compile(r"[\(\[\{]\s*(N\d{6})\s*[\)\]\}]")


def parse_chain_list_entry(raw: str, line: int, number: int | None) -> ChainListEntry:
    explicit_ids = EXPLICIT_ID_TOKEN_RE.findall(raw)
    if explicit_ids:
        raw = collapse_ws(EXPLICIT_ID_TOKEN_RE.sub(" ", raw))
    name_part, extra_notes = _split_bold_entry(raw)
    text = strip_markdown(name_part)
    composite = bool(ARROW_RE.search(text))
    text = re.sub(r"^(parallel authorities|transmitters?|coupled narrators?)\s*:\s*", "", text, flags=re.IGNORECASE)
    notes = list(extra_notes)
    latin, arabic_runs = _split_arabic_runs(text)
    # Latin parentheticals that are notes (e.g. "(compiler; not an additional witness)").
    for paren in re.findall(r"\(([^()]*)\)", latin):
        p = collapse_ws(paren)
        if p and (re.search(r"[a-z]", p[:1]) or re.search(r"\b(compiler|context|only|citation|cited|father|note|not)\b", p, re.IGNORECASE)):
            notes.append(p)
    latin_names = collapse_ws(re.sub(r"\(([^()]*)\)", lambda m: "" if collapse_ws(m.group(1)) in notes else m.group(0), latin))
    latin_names = latin_names.strip(" ,;:—–-")
    # Alternatives: "A / B", "A, or B", "A or B", "A and B".
    alts = [a for a in re.split(r"\s*/\s*|,?\s+or\s+", latin_names) if a.strip()]
    english: list[str] = []
    for alt in alts:
        english.extend(split_coupled(alt.strip(" ,;")))
    english = [collapse_ws(e).strip(" ,;:") for e in english if collapse_ws(e).strip(" ,;:")]
    arabic: list[str] = []
    for run in arabic_runs:
        arabic.extend([collapse_ws(a) for a in re.split(r"\s*/\s*|\s+أو\s+", run) if collapse_ws(a)])
    is_compiler = any(re.search(r"\bcompiler\b", n, re.IGNORECASE) for n in notes) and not re.search(
        r"\binformant\b", " ".join(notes), re.IGNORECASE)
    is_gap = bool(GAP_RE.search(text)) or text.strip().startswith("[")
    return ChainListEntry(number=number, english=english, arabic=arabic, notes=notes, raw=raw.strip(),
                          line=line, composite=composite, explicit_ids=explicit_ids,
                          is_compiler=is_compiler, is_gap=is_gap)


def parse_chain_lists(section: Section) -> list[ChainList]:
    lists: list[ChainList] = []
    current = ChainList(route_key=None, label=None)
    for line_no, line in section.all_lines():
        if not line.strip() or line.strip() == "---" or line.lstrip().startswith("#"):
            continue
        label_match = LABEL_LINE_RE.match(line)
        if label_match:
            label = strip_markdown(label_match.group(1))
            if current.entries or current.notes:
                lists.append(current)
            current = ChainList(route_key=_label_route_key(label), label=label)
            continue
        item = LIST_ITEM_RE.match(line)
        if item:
            number = int(item.group(1)) if item.group(1) else None
            entry = parse_chain_list_entry(item.group(2), line_no, number)
            entry.group_label = current.label
            if current.label and re.search(r"\b(compilation|compiler|collector)\b", current.label, re.IGNORECASE):
                entry.is_compiler = True
            current.entries.append(entry)
        else:
            current.notes.append(strip_markdown(line))
    if current.entries or current.notes:
        lists.append(current)
    # Group labels such as "Transmitter of the compilation:" split one route's list into
    # several blocks.  Merge consecutive blocks that carry no route number.
    merged: list[ChainList] = []
    for cl in lists:
        if merged and cl.route_key is None and merged[-1].route_key is None:
            merged[-1].entries.extend(cl.entries)
            merged[-1].notes.extend(cl.notes)
        else:
            merged.append(cl)
    return [cl for cl in merged if cl.entries]


# --------------------------------------------------------------------------- #
# Alignment of a route with its numbered chain list
# --------------------------------------------------------------------------- #

def _entry_similarity(elem: Element, entry: ChainListEntry) -> tuple[float, str | None, str | None]:
    if entry.composite:
        return 0.0, None, None
    if elem.kind == "gap":
        return (1.0, None, None) if entry.is_gap else (0.0, None, None)
    if entry.is_gap:
        return 0.0, None, None
    forms = [elem.name] + ([elem.expanded] if elem.expanded else []) + elem.aliases
    best, best_alt, best_ar = 0.0, None, None
    for idx, alt in enumerate(entry.english or []):
        alt_tokens = content_tokens(alt)
        for form in forms:
            sim = token_overlap(content_tokens(form), alt_tokens)
            if sim > best:
                best, best_alt = sim, alt
                best_ar = entry.arabic[idx] if idx < len(entry.arabic) else (entry.arabic[0] if len(entry.arabic) == 1 else None)
    if not entry.english and entry.arabic:
        best_ar = entry.arabic[0]
    return best, best_alt, best_ar


def align_route_with_list(elements: list[Element], entries: list[ChainListEntry]):
    """Monotone alignment maximising name similarity.  Returns list of
    ``(element_index, entry_index, similarity, alt_name, alt_arabic)``."""
    n, m = len(elements), len(entries)
    sims = [[_entry_similarity(elements[i], entries[j]) for j in range(m)] for i in range(n)]
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    move = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            options = [(score[i + 1][j], "skip_e"), (score[i][j + 1], "skip_l")]
            sim = sims[i][j][0]
            if sim >= 0.5:
                options.append((score[i + 1][j + 1] + sim, "match"))
            best = max(options, key=lambda o: (o[0], o[1] == "match"))
            score[i][j], move[i][j] = best
    pairs = []
    i = j = 0
    while i < n and j < m:
        mv = move[i][j]
        if mv == "match":
            sim, alt, ar = sims[i][j]
            pairs.append((i, j, sim, alt, ar))
            i, j = i + 1, j + 1
        elif mv == "skip_e":
            i += 1
        else:
            j += 1
    return pairs


# --------------------------------------------------------------------------- #
# Record parsing
# --------------------------------------------------------------------------- #

def _collect_fields(root: Section) -> dict[str, str]:
    fields: dict[str, str] = {}
    candidates: list[tuple[str, str, int]] = []
    # Fields in the preamble (before the first H2) and in reference-like sections.
    for sec in root.walk():
        if sec.level == 0 or sec.level == 1 or REFERENCE_SECTION_RE.search(sec.title):
            candidates.extend(extract_fields(sec.lines, plain=bool(REFERENCE_SECTION_RE.search(sec.title))))
    for key, value, _ in candidates:
        norm = key.strip().lower()
        if norm not in fields:
            fields[norm] = value
    if fields.get("compiler"):
        fields["compiler"] = clean_person_name(fields["compiler"])
    return fields


def clean_person_name(value: str) -> str:
    """Strip Arabic glosses, death dates and trailing punctuation from a name field."""
    value = re.sub(r"\([^()]*[\u0600-\u06FF][^()]*\)", " ", value)
    value = re.sub(r",?\s*\(?d\.\s*\d+.*$", "", value)
    value = re.sub(r"[\u0600-\u06FF]+", " ", value)
    return collapse_ws(value).strip(" ,;.:")


def _flow_statements(section: Section):
    """Yield statement dicts from one flow section."""
    label = None
    for line_no, raw in section.lines:
        line = raw.strip()
        if not line or line == "---":
            continue
        inline = INLINE_LABEL_RE.match(line)
        if inline and ARROW_RE.search(inline.group(2)) and not ARROW_RE.search(inline.group(1)):
            lab = strip_markdown(inline.group(1))
            if lab.lower().startswith("direction"):
                yield {"kind": "note", "text": strip_markdown(line), "line": line_no}
                continue
            yield {"kind": "chain", "label": lab, "text": inline.group(2), "line": line_no}
            continue
        label_match = LABEL_LINE_RE.match(line)
        if label_match and not ARROW_RE.search(line):
            label = strip_markdown(label_match.group(1))
            continue
        if ARROW_RE.search(line):
            if re.match(r"^\s*\*\*direction", line, re.IGNORECASE):
                yield {"kind": "note", "text": strip_markdown(line), "line": line_no}
                continue
            yield {"kind": "chain", "label": label, "text": line, "line": line_no}
        else:
            yield {"kind": "note", "text": strip_markdown(line), "line": line_no}


def parse_record(text: str, rel_path: str, folder: str, filename_stem: str) -> NarrationRecord:
    text = nfc(text)
    issues: list[dict] = []
    root = parse_sections(text)
    narration_id, _ = find_narration_id(text)
    if not narration_id:
        issues.append(_issue("missing-narration-id", "warning",
                             f"No narration ID found; the filename '{filename_stem}' is used instead."))
        narration_id = filename_stem
    elif narration_id != filename_stem:
        issues.append(_issue("id-filename-mismatch", "warning",
                             f"Narration ID '{narration_id}' differs from the filename '{filename_stem}'."))
    id_match = ID_FORMAT_RE.match(narration_id)
    id_prefix = id_match.group(1) if id_match else None
    if not id_match:
        issues.append(_issue("unrecognised-id-format", "info",
                             f"Narration ID '{narration_id}' does not follow the PREFIX-NUMBER convention."))

    fields = _collect_fields(root)
    if "compiler" not in fields:
        # e.g. "Collection: al-Muʿjam al-Kabīr (المعجم الكبير) — Abū al-Qāsim al-Ṭabarānī"
        coll = fields.get("collection") or fields.get("compilation") or ""
        if " — " in coll:
            candidate = collapse_ws(coll.rsplit(" — ", 1)[1])
            if candidate and not contains_arabic(candidate):
                fields["compiler"] = candidate
                fields["compiler (from collection field)"] = candidate
    title = first_heading(root)
    has_matn = any("matn" in s.title_lower for s in root.walk() if s.level)

    # ---------------- flow sections ----------------
    flow_sections = [s for s in root.walk() if s.level and "flow" in s.title_lower]
    groups: dict[str, dict] = {}
    for sec in flow_sections:
        ctx = _route_context(sec)
        grp = groups.setdefault(ctx, {"en": [], "ar": [], "notes": [], "section_script": []})
        sec_script = "ar" if ("arabic" in sec.title_lower or contains_arabic(sec.title)) and "english" not in sec.title_lower else (
            "en" if "english" in sec.title_lower else None)
        for st in _flow_statements(sec):
            if st["kind"] == "note":
                grp["notes"].append((st["text"], st["line"]))
                continue
            line_text = st["text"]
            script = "ar" if is_mainly_arabic(line_text) else "en"
            label_script = _label_script(st["label"])
            if label_script and label_script != script:
                issues.append(_issue("flow-label-script-mismatch", "info",
                                     f"Flow line labelled '{st['label']}' is written in the other script.", st["line"]))
            st["script"] = script
            st["route_key"] = _label_route_key(st["label"]) or _label_route_key(ctx)
            st["context"] = ctx
            st["section_script"] = sec_script
            grp[script].append(st)

    chain_list_sections = [s for s in root.walk() if s.level and (
        "chain of transmission" in s.title_lower or "numbered chain" in s.title_lower)]

    routes: list[Route] = []
    flow_notes_all: list[str] = []
    statement_counter = 0
    used_route_nos: set[str] = set()
    for ctx, grp in groups.items():
        notes = [n for n, _ in grp["notes"]]
        flow_notes_all.extend(notes)
        en, ar = grp["en"], grp["ar"]
        if not en and ar:
            issues.append(_issue("arabic-only-flow", "warning",
                                 "Isnad Flow contains Arabic chain lines but no English chain line; the Arabic line is used for names."))
            en = ar
            ar = []
        keyed = all(s["route_key"] for s in en) and all(s["route_key"] for s in ar) and ar
        ar_by_key = {s["route_key"]: s for s in ar} if keyed else {}
        # Chain lists that belong to this context (route sections in DUQ-style files).
        ctx_lists = []
        for cl_sec in chain_list_sections:
            if _route_context(cl_sec) == ctx:
                ctx_lists.extend(parse_chain_lists(cl_sec))
        if not ctx_lists and ctx:
            for cl_sec in chain_list_sections:
                ctx_lists.extend(parse_chain_lists(cl_sec))
        note_flags = set()
        borrowed_ids: list[str] = []
        for note in notes:
            for flag, pattern in NOTE_FLAG_RULES:
                if pattern.search(note):
                    note_flags.add(flag)
            if BORROWED_RE.search(note) or "not-reproduced" in note_flags:
                ids = [i for i in NARRATION_ID_TOKEN_RE.findall(note) if i != narration_id]
                if ids and BORROWED_RE.search(note):
                    borrowed_ids.extend(ids)

        for idx, st in enumerate(en):
            statement_counter += 1
            ar_st = ar_by_key.get(st["route_key"]) if keyed else (ar[idx] if idx < len(ar) else None)
            expanded_en = expand_flow_line(st["text"])
            expanded_ar = expand_flow_line(ar_st["text"]) if ar_st else []
            if any(t in st["text"] for t in "[]") and st["text"].count("[") != st["text"].count("]"):
                issues.append(_issue("unbalanced-brackets", "warning",
                                     "Flow line has unbalanced square brackets.", st["line"]))
            base_no = st["route_key"] or str(statement_counter)
            while base_no in used_route_nos:
                base_no = f"{base_no}.{statement_counter}"
            used_route_nos.add(base_no)
            arabic_aligned = bool(ar_st) and len(expanded_ar) == len(expanded_en) and all(
                len(a.elements) == len(e.elements) for a, e in zip(expanded_ar, expanded_en))
            if ar_st and not arabic_aligned:
                issues.append(_issue("arabic-english-flow-mismatch", "info",
                                     f"Arabic flow for route {base_no} does not align element-by-element with the English flow; Arabic names are taken from the chain list where possible.",
                                     st["line"]))
            # Matching chain list for this route.
            chain_list = None
            if ctx_lists:
                keyed_lists = {cl.route_key: cl for cl in ctx_lists if cl.route_key}
                if st["route_key"] and st["route_key"] in keyed_lists:
                    chain_list = keyed_lists[st["route_key"]]
                elif len(ctx_lists) == 1:
                    chain_list = ctx_lists[0]
                elif idx < len(ctx_lists):
                    chain_list = ctx_lists[idx]

            for b_idx, exp in enumerate(expanded_en):
                suffix = "" if len(expanded_en) == 1 else chr(ord("a") + b_idx) if b_idx < 26 else f"-{b_idx + 1}"
                occ_id = f"{narration_id}#r{base_no}{suffix}"
                elements = [classify_element(e) for e in exp.elements]
                mentions = [Mention(position=i, element=el) for i, el in enumerate(elements)]
                if arabic_aligned:
                    for i, a_text in enumerate(expanded_ar[b_idx].elements):
                        mentions[i].arabic = arabic_element_name(a_text) or None
                route = Route(
                    occurrence_id=occ_id, route_no=f"{base_no}{suffix}", label=st["label"],
                    statement_index=statement_counter, branch=exp.branch, junctions=exp.junctions,
                    english_line=strip_markdown(st["text"]), arabic_line=strip_markdown(ar_st["text"]) if ar_st else None,
                    line_no=st["line"], mentions=mentions, notes=list(notes),
                )
                route.flags |= note_flags
                if exp.junctions:
                    route.flags.add("coupled-narrators")
                if exp.junctions > 1:
                    route.flags.add("multi-junction")
                if borrowed_ids:
                    route.borrowed_from = sorted(set(borrowed_ids))
                    route.flags.add("borrowed-chain")
                _apply_chain_list(route, chain_list, issues, fields.get("compiler"))
                _finalise_route_flags(route)
                routes.append(route)

    commentary = 0
    flow_ids = {id(s) for s in flow_sections}
    for sec in root.walk():
        if not sec.level or id(sec) in flow_ids:
            continue
        low = sec.title_lower
        if "isnad" in low.replace("ā", "a") or "isnād" in low or "chain of transmission" in low or "numbered chain" in low:
            continue
        commentary += sum(1 for _, ln in sec.lines if ARROW_RE.search(ln))

    if not flow_sections:
        issues.append(_issue("missing-flow-section", "warning", "No 'Isnad Flow' section found."))
    elif not routes:
        reason = "; ".join(flow_notes_all) if flow_notes_all else "the flow section contains no chain line"
        issues.append(_issue("no-isnad-data", "info", f"No recorded isnād: {reason}."))

    all_lists = []
    for cl_sec in chain_list_sections:
        all_lists.extend(parse_chain_lists(cl_sec))
    return NarrationRecord(
        narration_id=narration_id, path=rel_path, folder=folder, title=title, id_prefix=id_prefix,
        fields=fields, routes=routes, chain_lists=all_lists, flow_notes=flow_notes_all,
        commentary_chain_lines=commentary, issues=issues, has_flow_section=bool(flow_sections),
        has_matn=has_matn,
    )


def _apply_chain_list(route: Route, chain_list: ChainList | None, issues: list[dict],
                      compiler_field: str | None = None) -> None:
    """Use the record's numbered chain list as in-record evidence."""
    elements = [m.element for m in route.mentions]
    first = route.mentions[0].element if route.mentions else None
    if chain_list:
        usable = [e for e in chain_list.entries if not e.composite]
        pairs = align_route_with_list(elements, chain_list.entries)
        needed = max(1, int(round(0.6 * max(1, len(usable)))))
        if len(pairs) >= needed:
            for ei, li, sim, alt, ar in pairs:
                mention = route.mentions[ei]
                entry = chain_list.entries[li]
                if entry.is_compiler and ei == 0:
                    mention.role = "compiler-side"
                if len(entry.explicit_ids) == 1 and len(entry.english) <= 1:
                    mention.listed_id = entry.explicit_ids[0]
                if alt:
                    mention.listed_name = alt
                    el = mention.element
                    if strict_key(alt) == strict_key(el.name) or (el.expanded and strict_key(alt) == strict_key(el.expanded)):
                        mention.list_evidence = "same"
                    elif profile_compatible(el.name, alt):
                        mention.list_evidence = "expansion"
                    elif profile_compatible(alt, el.name):
                        mention.list_evidence = "abbreviation"
                    else:
                        mention.list_evidence = "variant"
                if ar:
                    mention.listed_arabic = ar
                    if not mention.arabic:
                        mention.arabic = ar
            regular = [ei for ei, li, *_ in pairs if not chain_list.entries[li].is_compiler]
            first_matched = regular[0] if regular else pairs[0][0]
            block_compiler = any(chain_list.entries[li].is_compiler and chain_list.entries[li].group_label
                                 for ei, li, *_ in pairs)
            compiler_at_start = any(chain_list.entries[li].is_compiler and ei == 0 for ei, li, *_ in pairs)
            if block_compiler and regular:
                # e.g. "Transmitter of the compilation:" block followed by "Transmitters from X:".
                route.boundary = first_matched
                route.boundary_basis = ("chain list separates the transmitter(s) of the compilation; "
                                        f"the chain of transmission begins at flow position {first_matched + 1}")
            elif compiler_at_start:
                route.boundary = 1
                route.boundary_basis = "chain list marks the first flow element as the compiler"
            elif first_matched <= 2:
                route.boundary = first_matched
                route.boundary_basis = (
                    "numbered chain of transmission begins at flow position "
                    f"{first_matched + 1}" if first_matched else
                    "numbered chain of transmission includes every flow element")
        else:
            issues.append(_issue("chain-list-unaligned", "info",
                                 f"Route {route.route_no}: the numbered chain of transmission could not be aligned with the Isnad Flow; the compiler-side boundary is undetermined.",
                                 route.line_no))
    if route.boundary is None and first is not None and first.citation:
        route.boundary, route.boundary_basis = 1, "first flow element is marked as a citation"
    if route.boundary is None and first is not None and first.kind == "narrator" and compiler_field:
        if tokens_contained(sorted(set(content_tokens(first.name))), sorted(set(content_tokens(compiler_field)))) or \
                set(content_tokens(first.name)) <= set(content_tokens(compiler_field)):
            route.boundary = 1
            route.boundary_basis = "first flow element matches the record's Compiler field"
    for i, mention in enumerate(route.mentions):
        if route.boundary is not None and i < route.boundary:
            mention.role = "compiler-side"


def _finalise_route_flags(route: Route) -> None:
    kinds = [m.element.kind for m in route.mentions]
    if "gap" in kinds:
        route.flags.add("gap")
    if "anonymous" in kinds:
        route.flags.add("anonymous-narrator")
    if "descriptor" in kinds:
        route.flags.add("descriptor")
    if any(m.element.citation for m in route.mentions):
        route.flags.add("citation-link")
    if len([k for k in kinds if k == "narrator"]) < 2:
        route.flags.add("too-short")
