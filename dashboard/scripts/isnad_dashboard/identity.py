"""Conservative narrator identity resolution.

Two *standards* are produced for every narrator mention:

Confirmed standard
    Mentions are treated as the same narrator only when
    (1) they share an identical *specific* name form (orthographic variants such as
        ʿUrwa/ʿUrwah or ʿ/' glyphs are not differences), or
    (2) the narration record itself documents the equivalence (bracketed editorial
        expansion, a parenthetical alternative name, the record's own numbered
        chain of transmission at the same position, or the record's "Compiler"
        field for the collector who heads the chain), or
    (3) a scholar has confirmed it in ``dashboard/config/narrator_identities.toml``.
    Short (single-component) and very common two-part names are *not* merged
    across records: such a mention stays a record-scoped, unresolved identity.

    When the canonical register resolves a mention (``canonical.py``: explicit
    ID, reviewed mapping, record-scoped alias or unique global alias), that
    resolution is authoritative: the mention receives the register's permanent
    narrator ID and its name forms are *not* fed into the name-based matching
    below, so a form that is safe in one record never leaks into another.
    Rules (1) and (2) then only apply to mentions the register leaves unresolved.

Provisional standard
    Additionally accepts *potential* matches (diacritic-insensitive spelling,
    identical content tokens, a shorter form contained in exactly one longer form,
    identical Arabic, near-identical spelling, transmitter context, or "proposed"
    register entries).  Every potential match records its reason so that it can
    be reviewed.  Provisional results are always labelled as such.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .records import Mention, NarrationRecord, Route
from .text import (arabic_key, content_tokens, levenshtein, loose_key, name_specificity,
                   profile_compatible, short_hash, strict_key, token_overlap)


class UnionFind:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: str) -> str:
        self.add(x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb

    def groups(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for x in sorted(self.parent):
            out[self.find(x)].append(x)
        return out


@dataclass
class RegisterEntry:
    index: int
    reg_id: str | None
    name: str
    arabic: str | None
    forms: list[str]
    records: list[str]
    status: str
    evidence: str


@dataclass
class Register:
    entries: list[RegisterEntry] = field(default_factory=list)
    distinct: list[tuple[set[str], str]] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)

    def lookup(self, key: str, narration_id: str, status: str) -> RegisterEntry | None:
        index = self.__dict__.get("_index")
        if index is None or self.__dict__.get("_indexed") != len(self.entries):
            index = {}
            for entry in self.entries:
                for form in entry.forms:
                    index.setdefault((entry.status, strict_key(form)), []).append(entry)
            self.__dict__["_index"], self.__dict__["_indexed"] = index, len(self.entries)
        # Record-scoped entries take precedence over global ones.
        candidates = index.get((status, key), [])
        for entry in candidates:
            if entry.records and narration_id in entry.records:
                return entry
        for entry in candidates:
            if not entry.records:
                return entry
        return None

    def is_distinct(self, keys_a: set[str], keys_b: set[str]) -> bool:
        for forms, _ in self.distinct:
            if forms & keys_a and forms & keys_b and not (keys_a & keys_b):
                return True
        return False


def load_register(data: dict | None) -> Register:
    reg = Register()
    if not data:
        return reg
    seen: dict[str, int] = {}
    for idx, raw in enumerate(data.get("identity", []) or []):
        name = (raw.get("name") or "").strip()
        aliases = [a.strip() for a in (raw.get("aliases") or []) if isinstance(a, str) and a.strip()]
        forms = ([name] if name else []) + aliases
        status = (raw.get("status") or "confirmed").strip().lower()
        if status not in {"confirmed", "proposed"}:
            reg.issues.append({"code": "register-bad-status", "severity": "error",
                               "message": f"Register identity #{idx + 1} ('{name}') has unknown status '{status}'."})
            continue
        if not forms:
            reg.issues.append({"code": "register-empty", "severity": "error",
                               "message": f"Register identity #{idx + 1} has no name or aliases."})
            continue
        records = [str(r).strip() for r in (raw.get("records") or []) if str(r).strip()]
        entry = RegisterEntry(index=idx, reg_id=(raw.get("id") or None), name=name or aliases[0],
                              arabic=raw.get("arabic") or None, forms=forms, records=records,
                              status=status, evidence=(raw.get("evidence") or "").strip())
        if status == "confirmed" and not records:
            for form in forms:
                key = strict_key(form)
                if key in seen and seen[key] != idx:
                    reg.issues.append({"code": "register-conflict", "severity": "error",
                                       "message": f"Name form '{form}' is assigned to more than one confirmed register identity."})
                seen[key] = idx
        reg.entries.append(entry)
    for raw in data.get("distinct", []) or []:
        forms = {strict_key(f) for f in (raw.get("forms") or []) if isinstance(f, str) and f.strip()}
        if len(forms) >= 2:
            reg.distinct.append((forms, (raw.get("evidence") or "").strip()))
    return reg


@dataclass
class Identity:
    id: str
    kind: str                         # shared | scoped | anonymous | descriptor | gap
    display: str
    status: str
    forms: Counter = field(default_factory=Counter)
    arabic: Counter = field(default_factory=Counter)
    keys: set[str] = field(default_factory=set)
    evidence: list[dict] = field(default_factory=list)
    register_id: str | None = None
    register_status: str | None = None
    narration_id: str | None = None   # for record-scoped identities
    specificity: str | None = None
    mentions: list[tuple[str, int]] = field(default_factory=list)   # (occurrence_id, position)

    def best_arabic(self) -> str | None:
        return self.arabic.most_common(1)[0][0] if self.arabic else None


@dataclass
class IdentityResult:
    identities: dict[str, Identity]
    confirmed: dict[tuple[str, int], str]          # (occurrence_id, position) -> identity id
    provisional: dict[tuple[str, int], str]        # (occurrence_id, position) -> provisional id
    provisional_groups: dict[str, dict]            # provisional id -> {members, display, reasons}
    potential_links: list[dict]
    ambiguous: list[dict]
    issues: list[dict]


def _same_or_contained(a: list[str], b: list[str]) -> bool:
    """Context comparison of two neighbour names (raw token containment)."""
    sa, sb = set(a), set(b)
    return bool(sa and sb) and (sa <= sb or sb <= sa)


def _forms_for_mention(mention: Mention, compiler_field: str | None) -> list[tuple[str, str]]:
    el = mention.element
    forms = [(el.name, "recorded")]
    if el.expanded:
        forms.append((el.expanded, "bracketed editorial expansion"))
    for alias in el.aliases:
        forms.append((alias, "parenthetical alternative name"))
    if mention.listed_name and mention.list_evidence in {"same", "expansion", "abbreviation"}:
        forms.append((mention.listed_name, "record's numbered chain of transmission"))
    if (compiler_field and mention.role == "compiler-side"
            and content_tokens(el.name)
            and set(content_tokens(el.name)) <= set(content_tokens(compiler_field))):
        forms.append((compiler_field, "record's Compiler field"))
    out, seen = [], set()
    for form, basis in forms:
        key = strict_key(form)
        if key and key not in seen:
            seen.add(key)
            out.append((form, basis))
    return out


CANONICAL_BASIS_LABELS = {
    "explicit-id": "narrator ID written in the narration file",
    "mapping": "reviewed occurrence mapping (scholarly register)",
    "scoped-alias": "record-scoped alias (scholarly register)",
    "global-alias": "register name form",
}


def resolve_identities(records: list[NarrationRecord], register: Register,
                       source_compiler: dict[str, str | None] | None = None,
                       canonical=None, creg=None) -> IdentityResult:
    """Resolve every mention under the confirmed and the provisional standard.

    ``canonical`` (a :class:`canonical.CanonicalResult`) and ``creg`` (the
    :class:`register.CanonicalRegister`) are optional; when given, canonical
    resolutions take precedence over name-based matching.
    """
    uf = UnionFind()
    canonical_ids: set[str] = set()
    canonical_evidence: dict[str, list[dict]] = defaultdict(list)
    key_forms: dict[str, Counter] = defaultdict(Counter)
    union_evidence: list[dict] = []
    reg_nodes: dict[str, RegisterEntry] = {}
    mention_plan: dict[tuple[str, int], tuple] = {}
    issues = list(register.issues)
    source_compiler = source_compiler or {}

    # ---- pass 1: in-record evidence and register (confirmed standard) ----
    for rec in records:
        compiler_field = rec.fields.get("compiler") or source_compiler.get(rec.path)
        for route in rec.routes:
            for m in route.mentions:
                slot = (route.occurrence_id, m.position)
                kind = m.element.kind
                if kind != "narrator":
                    mention_plan[slot] = (kind,)
                    continue
                forms = _forms_for_mention(m, compiler_field)
                can = canonical.resolutions.get(slot) if canonical is not None else None
                if can is not None and can.id and creg is not None and can.id in creg.identities:
                    person = creg.identities[can.id]
                    node = f"CAN#{person.id}"
                    if node not in reg_nodes:
                        reg_nodes[node] = RegisterEntry(index=-1, reg_id=person.id, name=person.name,
                                                        arabic=person.arabic, forms=[], records=[],
                                                        status="confirmed", evidence=person.evidence)
                    uf.add(node)
                    canonical_ids.add(person.id)
                    ev = {"type": CANONICAL_BASIS_LABELS.get(can.basis, can.basis),
                          "a": can.via_form or m.element.name, "b": person.name,
                          "record": rec.narration_id, "detail": can.evidence}
                    seen_ev = canonical_evidence[person.id]
                    if (len(seen_ev) < 60 and not any(
                            e["type"] == ev["type"] and e["a"] == ev["a"] and e["detail"] == ev["detail"] for e in seen_ev)):
                        seen_ev.append(ev)
                    mention_plan[slot] = ("shared", node, forms)
                    continue
                reg_entry = None
                if canonical is None:
                    for form, _ in forms:
                        reg_entry = register.lookup(strict_key(form), rec.narration_id, "confirmed")
                        if reg_entry:
                            break
                specific = [(f, b) for f, b in forms if name_specificity(f) == "specific"]
                for f, _ in forms:
                    key_forms[strict_key(f)][f] += 1
                if reg_entry:
                    node = f"REG#{reg_entry.index}"
                    reg_nodes[node] = reg_entry
                    uf.add(node)
                    for f, b in specific:
                        uf.union(node, strict_key(f))
                    union_evidence.append({"type": "scholarly register (confirmed)", "a": m.element.name,
                                           "b": reg_entry.name, "record": rec.narration_id,
                                           "detail": reg_entry.evidence})
                    mention_plan[slot] = ("shared", node, forms)
                    continue
                if specific:
                    base = strict_key(specific[0][0])
                    uf.add(base)
                    for f, b in specific[1:]:
                        uf.union(base, strict_key(f))
                        union_evidence.append({"type": b, "a": specific[0][0], "b": f,
                                               "record": rec.narration_id, "detail": ""})
                    if forms[0][1] == "recorded" and name_specificity(forms[0][0]) != "specific":
                        # Short recorded form resolved through a documented in-record expansion.
                        union_evidence.append({"type": specific[0][1], "a": forms[0][0], "b": specific[0][0],
                                               "record": rec.narration_id, "detail": "record-level resolution"})
                    mention_plan[slot] = ("shared", base, forms)
                else:
                    mention_plan[slot] = ("scoped", strict_key(m.element.name), forms)

    # Structural agreement: a specific form with at least three name components that
    # agrees (kunya, ism, nasab in order, nisbas) with exactly one longer form, which
    # only adds further components (e.g. "Abū Bakr Aḥmad ibn al-Ḥusayn al-Bayhaqī" and
    # "Abū Bakr Aḥmad ibn al-Ḥusayn ibn ʿAlī al-Bayhaqī").
    specific_keys = sorted({k for k in key_forms if name_specificity(k) == "specific"})
    rep_form = {k: key_forms[k].most_common(1)[0][0] for k in specific_keys}
    tok_index: dict[str, set[str]] = defaultdict(set)
    for k in specific_keys:
        for t in content_tokens(rep_form[k]):
            tok_index[t].add(k)
    for k in specific_keys:
        form = rep_form[k]
        toks = content_tokens(form)
        if len(toks) < 3:
            continue
        pool = set.intersection(*(tok_index[t] for t in toks)) - {k}
        holders = sorted(h for h in pool if len(content_tokens(rep_form[h])) > len(toks)
                         and profile_compatible(form, rep_form[h]))
        roots = sorted({uf.find(h) for h in holders} - {uf.find(k)})
        if len(roots) == 1 and not register.is_distinct({k}, {h for h in holders if uf.find(h) == roots[0]}):
            target = sorted(h for h in holders if uf.find(h) == roots[0])[0]
            uf.union(k, target)
            union_evidence.append({"type": "structural agreement of three or more name components",
                                   "a": form, "b": rep_form[target], "record": None,
                                   "detail": "the longer form only adds further name components"})

    # Register entries apply to every listed form even when no record links them.
    for node, entry in reg_nodes.items():
        for form in entry.forms:
            if name_specificity(form) == "specific" and not entry.records:
                uf.union(node, strict_key(form))

    # ---- build identities ----
    identities: dict[str, Identity] = {}
    comp_identity: dict[str, str] = {}
    groups = uf.groups()
    for root, members in groups.items():
        regs = [reg_nodes[m] for m in members if m in reg_nodes]
        keys = [m for m in members if m not in reg_nodes]
        if len({r.reg_id or r.name for r in regs}) > 1:
            issues.append({"code": "register-entries-linked", "severity": "warning",
                           "message": "Register identities were linked by in-record evidence: "
                                      + ", ".join(r.name for r in regs)})
        if regs:
            entry = regs[0]
            ident_id = entry.reg_id or f"R-{short_hash(strict_key(entry.name), 8)}"
        else:
            anchor = max(keys, key=lambda k: (len(content_tokens(k)), len(k), [-ord(c) for c in k]))
            ident_id = f"N-{short_hash(anchor, 8)}"
        ident = identities.get(ident_id)
        if ident is None:
            ident = Identity(id=ident_id, kind="shared", display="", status="")
            identities[ident_id] = ident
        ident.keys.update(keys)
        if regs:
            ident.register_id = regs[0].reg_id
            ident.register_status = "confirmed"
            if regs[0].arabic:
                ident.arabic[regs[0].arabic] += 1000
        for m in members:
            comp_identity[m] = ident_id

    confirmed: dict[tuple[str, int], str] = {}
    mention_info: dict[tuple[str, int], tuple[Route, Mention, NarrationRecord]] = {}
    for rec in records:
        for route in rec.routes:
            for m in route.mentions:
                slot = (route.occurrence_id, m.position)
                mention_info[slot] = (route, m, rec)
                plan = mention_plan[slot]
                kind = plan[0]
                if kind in {"gap", "anonymous", "descriptor"}:
                    prefix = {"gap": "G", "anonymous": "A", "descriptor": "D"}[kind]
                    ident_id = f"{prefix}-{short_hash(route.occurrence_id + '#' + str(m.position), 8)}"
                    ident = Identity(id=ident_id, kind=kind, display=m.element.name,
                                     status={"gap": "omitted link (placeholder)",
                                             "anonymous": "unresolved reference (unnamed narrator)",
                                             "descriptor": "unresolved reference (descriptive text)"}[kind],
                                     narration_id=rec.narration_id)
                    ident.forms[m.element.name] += 1
                    if m.arabic:
                        ident.arabic[m.arabic] += 1
                    identities[ident_id] = ident
                elif kind == "shared":
                    ident_id = comp_identity[plan[1]]
                    ident = identities[ident_id]
                else:
                    key = plan[1]
                    ident_id = f"U-{short_hash(key + '@' + rec.narration_id, 8)}"
                    ident = identities.get(ident_id)
                    if ident is None:
                        spec = name_specificity(m.element.name)
                        ident = Identity(id=ident_id, kind="scoped", display=m.element.name,
                                         status="ambiguous: short name form" if spec in {"short", "empty"}
                                         else "ambiguous: common name",
                                         narration_id=rec.narration_id, specificity=spec)
                        ident.keys.add(key)
                        identities[ident_id] = ident
                ident.mentions.append(slot)
                if kind in {"shared", "scoped"}:
                    ident.forms[m.element.name] += 1
                    for f, _ in plan[2][1:]:
                        ident.forms[f] += 0     # keep documented forms visible
                    if m.arabic:
                        ident.arabic[m.arabic] += 1
                    if m.listed_arabic and m.listed_arabic != m.arabic:
                        ident.arabic[m.listed_arabic] += 0
                confirmed[slot] = ident_id

    # Display names and statuses for shared identities.
    for ident in identities.values():
        if ident.kind != "shared":
            continue
        recorded = Counter({f: c for f, c in ident.forms.items() if c > 0})
        reg_names = [e.name for n, e in reg_nodes.items() if comp_identity.get(n) == ident.id]
        if reg_names:
            ident.display = reg_names[0]
            ident.status = "confirmed (scholarly register)"
            if ident.id in canonical_ids and creg is not None and creg.identities[ident.id].status != "accepted":
                ident.status = f"{creg.identities[ident.id].status} in the scholarly register (ID written in the record)"
            ident.evidence.extend(canonical_evidence.get(ident.id, []))
        else:
            specific = [f for f in recorded if name_specificity(f) == "specific"] or list(recorded) or list(ident.forms)
            ident.display = max(specific, key=lambda f: (recorded.get(f, 0), len(content_tokens(f)), f))
            ident.status = "confirmed (single name form)" if len(ident.keys) <= 1 else "confirmed (with established aliases)"
        ident.specificity = "specific"
    for ev in union_evidence:
        a_key, b_key = strict_key(ev["a"]), strict_key(ev["b"])
        target = None
        for k in (a_key, b_key):
            if k in comp_identity:
                target = comp_identity[k]
                break
        if target is None and uf.find(b_key) in comp_identity:
            target = comp_identity[uf.find(b_key)]
        if target and target in identities and len(identities[target].evidence) < 60:
            if ev not in identities[target].evidence:
                identities[target].evidence.append(ev)

    # ---- provisional standard ----
    prov = UnionFind()
    potential_links: list[dict] = []
    ambiguous: list[dict] = []
    shared = [i for i in identities.values() if i.kind == "shared"]
    scoped = [i for i in identities.values() if i.kind == "scoped"]
    for ident in shared + scoped:
        prov.add(ident.id)

    forms_of = {i.id: (list(i.forms) or [i.display]) for i in shared + scoped}
    keys_of = {i.id: {strict_key(f) for f in forms_of[i.id]} for i in shared + scoped}
    loose_of = {i.id: {loose_key(f) for f in forms_of[i.id]} for i in shared + scoped}
    toks_of = {i.id: [content_tokens(f) for f in forms_of[i.id]] for i in shared + scoped}
    arab_of = {i.id: {arabic_key(a) for a in i.arabic if arabic_key(a)} for i in shared + scoped}

    # Transmitter context: name tokens of adjacent narrators, per identity.
    # Direction matters: the next element in a flow is the teacher (narrated from),
    # the previous element is the student (narrated to).
    neighbours: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)
    for slot, (route, m, rec) in mention_info.items():
        ident_id = confirmed[slot]
        for adj, direction in ((m.position - 1, "student"), (m.position + 1, "teacher")):
            if 0 <= adj < len(route.mentions) and route.mentions[adj].element.kind == "narrator":
                neighbours[ident_id].append((direction, content_tokens(route.mentions[adj].element.name)))

    def group_neighbours(root: str) -> list[tuple[str, list[str]]]:
        out = []
        for member in members_of(root):
            out.extend(neighbours.get(member, []))
        return out

    def members_of(root: str) -> list[str]:
        return [x for x in prov.parent if prov.find(x) == root]

    def context_support(a_id: str, b_root: str) -> int:
        nb = group_neighbours(b_root)
        score = 0
        for direction, na in neighbours.get(a_id, []):
            if na and any(d == direction and t and _same_or_contained(na, t) for d, t in nb):
                score += 1
        return score

    # What the register proposes for mentions it leaves unresolved.  Where it has a
    # proposal, that proposal is the provisional answer: spelling heuristics do not
    # compete with it.
    proposed_targets: dict[str, list[tuple[str, str]]] = {}
    if creg is not None:
        for ident in shared + scoped:
            if ident.id in canonical_ids:
                continue
            targets: list[tuple[str, str]] = []
            for slot in ident.mentions:
                _, m, rec = mention_info[slot]
                for form, _ in mention_plan[slot][2]:
                    key = strict_key(form)
                    for cid in creg.scoped_proposed.get((key, rec.narration_id), []):
                        block = creg.scoped_evidence.get((key, rec.narration_id, cid))
                        targets.append((cid, (block.evidence if block else "") or creg.identities[cid].evidence))
                    for cid in creg.global_proposed.get(key, []):
                        targets.append((cid, creg.identities[cid].evidence))
            if targets:
                proposed_targets[ident.id] = targets

    def blocked(a: str, b: str) -> bool:
        # Two people the register keeps apart are never merged on name similarity:
        # the register is where such a merge has to be recorded.
        if a in canonical_ids and b in canonical_ids:
            return True
        if a in proposed_targets or b in proposed_targets:
            return True
        return register.is_distinct(keys_of[a], keys_of[b])

    def link(a: str, b: str, reason: str, detail: str = "", context: int | None = None) -> None:
        if a == b or blocked(a, b) or prov.find(a) == prov.find(b):
            return
        prov.union(a, b)
        potential_links.append({"a": a, "b": b, "reason": reason, "detail": detail,
                                "context": context if context is not None else 0})

    # (i) shared <-> shared potential matches
    by_loose: dict[str, list[str]] = defaultdict(list)
    by_tokens: dict[tuple, list[str]] = defaultdict(list)
    by_arabic: dict[str, list[str]] = defaultdict(list)
    for ident in shared:
        for lk in loose_of[ident.id]:
            by_loose[lk].append(ident.id)
        for toks in toks_of[ident.id]:
            if len(toks) >= 2:
                by_tokens[tuple(toks)].append(ident.id)
        for ak in arab_of[ident.id]:
            by_arabic[ak].append(ident.id)
    for lk, ids in sorted(by_loose.items()):
        ids = sorted(set(ids))
        for other in ids[1:]:
            link(ids[0], other, "same spelling apart from diacritics/apostrophes", lk)
    for toks, ids in sorted(by_tokens.items()):
        ids = sorted(set(ids))
        for other in ids[1:]:
            if all(profile_compatible(f, g) or profile_compatible(g, f)
                   for f in forms_of[ids[0]][:1] for g in forms_of[other][:1]):
                link(ids[0], other, "same name components (differs only in particles or article)", " ".join(toks))
    for ak, ids in sorted(by_arabic.items()):
        ids = sorted(set(ids))
        for other in ids[1:]:
            a_t = [t for ts in toks_of[ids[0]] for t in ts]
            b_t = [t for ts in toks_of[other] for t in ts]
            if token_overlap(a_t, b_t) >= 0.5:
                link(ids[0], other, "identical Arabic name", ak)

    shared_ids = sorted(i.id for i in shared)
    token_index: dict[str, set[str]] = defaultdict(set)
    for b in shared_ids:
        for tb in toks_of[b]:
            for t in tb:
                token_index[t].add(b)

    def compatible_holders(form: str, exclude: str | None = None) -> set[str]:
        toks = content_tokens(form)
        if not toks:
            return set()
        pools = [token_index.get(t, set()) for t in toks]
        pool = set.intersection(*pools) if pools else set()
        out = set()
        for b in pool:
            if b == exclude:
                continue
            for g in forms_of[b]:
                if strict_key(g) != strict_key(form) and len(content_tokens(g)) >= len(toks) and profile_compatible(form, g):
                    out.add(b)
                    break
        return out

    def best_root(a_id: str, candidate_ids: set[str]) -> tuple[str | None, list[str], int]:
        roots = sorted({prov.find(c) for c in candidate_ids} - {prov.find(a_id)})
        if not roots:
            return None, [], 0
        if len(roots) == 1:
            return roots[0], roots, context_support(a_id, roots[0])
        scored = sorted(((context_support(a_id, r), r) for r in roots), reverse=True)
        if scored[0][0] > 0 and scored[0][0] > scored[1][0]:
            return scored[0][1], roots, scored[0][0]
        return None, roots, 0

    # Shorter specific forms contained in longer specific forms.
    for a in shared_ids:
        holders: set[str] = set()
        for form in forms_of[a]:
            if name_specificity(form) == "specific":
                holders |= compatible_holders(form, exclude=a)
        if not holders:
            continue
        root, roots, ctx = best_root(a, holders)
        if root:
            target = sorted(h for h in holders if prov.find(h) == root)[0]
            reason = ("shorter name form agrees with exactly one longer name form" if len(roots) == 1
                      else "shorter name form; candidate chosen by shared transmitter context")
            link(a, target, reason, f"{len(roots)} candidate(s)", ctx)

    # Near-identical spellings (possible typos), compared within sorted neighbourhoods.
    loose_list = sorted(by_loose.items())
    for i, (lk_a, ids_a) in enumerate(loose_list):
        if len(lk_a) < 10:
            continue
        for lk_b, ids_b in loose_list[i + 1:i + 40]:
            if len(lk_b) >= 10 and abs(len(lk_a) - len(lk_b)) <= 1 and levenshtein(lk_a, lk_b, 1) <= 1:
                link(sorted(ids_a)[0], sorted(ids_b)[0], "near-identical spelling (possible typo)", f"{lk_a} / {lk_b}")

    # Proposed identifications and possible duplicates recorded in the canonical register.
    if creg is not None:
        for ident_id, targets in sorted(proposed_targets.items()):
            present = sorted({cid for cid, _ in targets if cid in identities and cid != ident_id})
            if len(present) == 1 and prov.find(ident_id) != prov.find(present[0]):
                detail = next(d for cid, d in targets if cid == present[0])
                prov.union(ident_id, present[0])
                potential_links.append({"a": ident_id, "b": present[0], "context": 0,
                                        "reason": "proposed in scholarly register", "detail": detail})
        for ids, note in creg.possible_duplicates:
            present = [i for i in ids if i in identities]
            for other in present[1:]:
                if prov.find(present[0]) != prov.find(other) and not creg.are_distinct(present[0], other):
                    prov.union(present[0], other)
                    potential_links.append({"a": present[0], "b": other, "context": 0,
                                            "reason": "possible duplicate noted in scholarly register", "detail": note})

    # Register entries marked "proposed" (register read without canonical resolution).
    for entry in register.entries:
        if entry.status != "proposed" or canonical is not None:
            continue
        keys = {strict_key(f) for f in entry.forms}
        hits = sorted({i.id for i in shared + scoped if keys_of[i.id] & keys and (
            not entry.records or i.kind == "shared" or i.narration_id in entry.records)})
        for other in hits[1:]:
            link(hits[0], other, "proposed in scholarly register", entry.evidence)

    # (ii) record-scoped short/common forms -> candidate identified narrators.
    no_candidate: dict[str, list[str]] = defaultdict(list)
    for ident in sorted(scoped, key=lambda x: x.id):
        if prov.find(ident.id) != ident.id and any(pl["a"] == ident.id or pl["b"] == ident.id for pl in potential_links):
            continue  # already linked by a proposed register entry
        if ident.id in proposed_targets:
            continue  # the register's own proposal stands (possibly: a separate person)
        candidates = set(by_loose.get(loose_key(ident.display), []))
        candidates |= compatible_holders(ident.display)
        for ak in arab_of[ident.id]:
            for b in by_arabic.get(ak, []):
                if profile_compatible(ident.display, forms_of[b][0]) or loose_key(ident.display) in loose_of[b]:
                    candidates.add(b)
        root, roots, ctx = best_root(ident.id, candidates)
        if root:
            target = sorted(c for c in candidates if prov.find(c) == root)[0]
            reason = ("short/common form agrees with exactly one identified narrator" if len(roots) == 1
                      else "short/common form; candidate chosen by shared transmitter context")
            link(ident.id, target, reason, f"{len(roots)} candidate(s)", ctx)
        elif roots:
            ambiguous.append({"id": ident.id, "form": ident.display, "record": ident.narration_id,
                              "candidates": sorted({sorted(c for c in candidates if prov.find(c) == r)[0] for r in roots})[:12],
                              "candidate_count": len(roots)})
        else:
            no_candidate[loose_key(ident.display)].append(ident.id)

    # (iii) unresolved short forms with no identified candidate: same name form across records.
    for lk, ids in sorted(no_candidate.items()):
        ids = sorted(ids)
        for other in ids[1:]:
            link(ids[0], other, "same short/common name form in different records (no identified narrator matches)", lk)
        for ident_id in ids:
            ambiguous.append({"id": ident_id, "form": identities[ident_id].display,
                              "record": identities[ident_id].narration_id, "candidates": [], "candidate_count": 0})

    provisional: dict[tuple[str, int], str] = {}
    provisional_groups: dict[str, dict] = {}
    pgroups = prov.groups()
    member_to_pid: dict[str, str] = {}
    for root, members in pgroups.items():
        anchor = max(members, key=lambda x: (identities[x].kind == "shared", len(identities[x].mentions), x))
        pid = "P" + anchor
        reasons = [pl for pl in potential_links if prov.find(pl["a"]) == root]
        provisional_groups[pid] = {
            "members": sorted(members),
            "display": identities[anchor].display,
            "anchor": anchor,
            "provisional": len(members) > 1,
            "links": reasons[:80],
        }
        for m in members:
            member_to_pid[m] = pid
    for slot, ident_id in confirmed.items():
        kind = identities[ident_id].kind
        if kind == "gap":
            provisional[slot] = "GAP"
        elif kind in {"anonymous", "descriptor"}:
            provisional[slot] = ident_id
        else:
            provisional[slot] = member_to_pid[ident_id]
    return IdentityResult(identities=identities, confirmed=confirmed, provisional=provisional,
                          provisional_groups=provisional_groups, potential_links=potential_links,
                          ambiguous=ambiguous, issues=issues)
