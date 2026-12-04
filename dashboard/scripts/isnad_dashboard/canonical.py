"""Resolution of narrator mentions to canonical register identities.

Every mention in every recorded route receives exactly one :class:`Resolution`.
The order of precedence is fixed and documented:

1. ``explicit-id``   – a narrator ID written in the narration file itself;
2. ``mapping``       – a reviewed ``[[mapping]]`` for this occurrence;
3. ``scoped-alias``  – an alias that the register accepts for this record only;
4. ``global-alias``  – a unique, evidenced global alias.

A mention is looked up through the forms that the *record itself* documents for
it: the recorded form, a bracketed editorial expansion, a parenthetical
alternative name, the record's own numbered chain of transmission and (for the
collector heading the chain) the record's Compiler field.  Nothing is ever
resolved through spelling similarity: similar names are only offered as
candidates on an unresolved mention.

Raw mentions are never altered; an unresolved mention stays a review item and is
never turned into a person.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .identity import _forms_for_mention
from .records import NarrationRecord, Route
from .register import CanonicalRegister
from .text import arabic_key, loose_key, name_specificity, profile_compatible, short_hash, strict_key

UNRESOLVED_REASONS = {
    "short": "short name form (a single name component): not safe to identify without evidence",
    "common": "common name shared by several narrators: not safe to identify without evidence",
    "specific": "name form is not in the register",
    "empty": "no identifying name component",
}


@dataclass
class Resolution:
    occurrence_id: str
    position: int
    kind: str                         # narrator | anonymous | gap | descriptor
    id: str | None = None             # canonical narrator ID (None when unresolved / not a narrator)
    basis: str = "unresolved"         # explicit-id | mapping | scoped-alias | global-alias | unresolved | not-a-narrator
    via_form: str | None = None       # the form that matched
    via_source: str | None = None     # where the record documents that form
    evidence: str = ""
    reason: str = ""                  # why the mention is unresolved
    candidates: list[dict] = field(default_factory=list)

    @property
    def resolved(self) -> bool:
        return self.id is not None


@dataclass
class CanonicalResult:
    resolutions: dict[tuple[str, int], Resolution]
    route_keys: dict[str, str]                    # occurrence id -> stable route key
    issues: list[dict]

    def get(self, occurrence_id: str, position: int) -> Resolution:
        return self.resolutions[(occurrence_id, position)]


def stable_route_keys(records: list[NarrationRecord]) -> dict[str, str]:
    """Content-based route keys: unchanged when routes are re-ordered or re-numbered.

    The key is derived from the narration ID and the recorded sequence of
    elements, so it changes only when the chain itself is edited.
    """
    keys: dict[str, str] = {}
    for rec in records:
        seen: dict[str, int] = {}
        for route in rec.routes:
            parts = []
            for m in route.mentions:
                parts.append("[gap]" if m.element.kind == "gap" else strict_key(m.element.name))
            digest = short_hash(rec.narration_id + "|" + ">".join(parts), 8)
            seen[digest] = seen.get(digest, 0) + 1
            suffix = "" if seen[digest] == 1 else f"-{seen[digest]}"
            keys[route.occurrence_id] = f"{rec.narration_id}~{digest}{suffix}"
    return keys


def _candidates(reg: CanonicalRegister, forms: list[tuple[str, str]], arabic: list[str],
                record: str, limit: int = 6) -> list[dict]:
    """Suggestions for an unresolved mention (never applied automatically)."""
    scored: dict[str, tuple[int, str]] = {}

    def add(ident_id: str, score: int, reason: str) -> None:
        if ident_id not in reg.identities or reg.identities[ident_id].status == "disputed":
            return
        if ident_id not in scored or scored[ident_id][0] < score:
            scored[ident_id] = (score, reason)

    for form, _ in forms:
        key = strict_key(form)
        for ident_id in reg.scoped_proposed.get((key, record), []):
            add(ident_id, 100, "proposed in the register for this record (awaiting acceptance)")
        for ident_id in reg.global_proposed.get(key, []):
            add(ident_id, 95, "name form of a proposed register identity (awaiting acceptance)")
        for ident_id, recs in reg.scoped_form_index.get(key, {}).items():
            others = sorted(r for r in recs if r != record)
            if others:
                add(ident_id, 80, f"the same form is a record-scoped alias of this narrator in {len(others)} other "
                                  f"record(s) ({', '.join(others[:4])}{'…' if len(others) > 4 else ''})")
        for ident_id in reg.loose_index.get(loose_key(form), set()):
            add(ident_id, 70, "same spelling apart from diacritics and apostrophes")
    for a in arabic:
        for ident_id in reg.arabic_index.get(arabic_key(a), set()):
            add(ident_id, 60, "identical Arabic name")
    if len(scored) < limit:
        recorded = forms[0][0] if forms else ""
        if recorded and name_specificity(recorded) != "empty":
            for ident in reg.identities.values():
                if ident.id in scored or ident.status == "disputed":
                    continue
                if any(strict_key(f) != strict_key(recorded) and profile_compatible(recorded, f)
                       for f in ident.all_forms()):
                    add(ident.id, 40, "shorter form agrees with the structure of this narrator's name")
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1][0], kv[0]))[:limit]
    return [{"id": i, "reason": r} for i, (_, r) in ranked]


def resolve_canonical(records: list[NarrationRecord], reg: CanonicalRegister,
                      source_compiler: dict[str, str | None] | None = None) -> CanonicalResult:
    source_compiler = source_compiler or {}
    issues: list[dict] = []
    resolutions: dict[tuple[str, int], Resolution] = {}
    route_keys = stable_route_keys(records)
    record_ids = {rec.narration_id for rec in records}

    # ---- mappings: index by record, verify that each one still has a target ----
    by_record: dict[str, list] = {}
    for mp in reg.mappings:
        by_record.setdefault(mp.record, []).append(mp)
    mapping_hits: dict[int, int] = {mp.index: 0 for mp in reg.mappings}

    def mapping_matches(mp, route: Route, position: int, name: str) -> bool:
        if mp.route and mp.route not in {route.route_no, route_keys[route.occurrence_id],
                                         route.occurrence_id}:
            return False
        if mp.position is not None and mp.position != position + 1:
            return False
        if mp.form and strict_key(mp.form) != strict_key(name):
            return False
        return True

    for rec in records:
        compiler_field = rec.fields.get("compiler") or source_compiler.get(rec.path)
        for route in rec.routes:
            for m in route.mentions:
                slot = (route.occurrence_id, m.position)
                el = m.element
                if el.kind != "narrator":
                    resolutions[slot] = Resolution(route.occurrence_id, m.position, el.kind, basis="not-a-narrator",
                                                   reason={"gap": "placeholder for omitted transmitters",
                                                           "anonymous": "unnamed transmitter",
                                                           "descriptor": "descriptive text, not a name"}[el.kind])
                    continue
                forms = _forms_for_mention(m, compiler_field)
                res = Resolution(route.occurrence_id, m.position, "narrator")
                where = f"{rec.narration_id} route {route.route_no}, position {m.position + 1} ('{el.name}')"

                # 1. explicit narrator ID written in the file
                explicit = [(x, src) for x, src in ((el.explicit_id, "Isnad Flow"), (m.listed_id, "chain of transmission")) if x]
                targets = []
                for raw_id, src in explicit:
                    current = reg.resolve_id(raw_id)
                    if current is None:
                        issues.append({"code": "explicit-id-dangling", "severity": "error", "path": rec.path,
                                       "narration_id": rec.narration_id, "occurrence": route.occurrence_id,
                                       "message": f"{where}: the narrator ID {raw_id} written in the {src} is not in the register."})
                    else:
                        targets.append((current, src, raw_id))
                if len({t[0] for t in targets}) > 1:
                    issues.append({"code": "explicit-id-conflict", "severity": "error", "path": rec.path,
                                   "narration_id": rec.narration_id, "occurrence": route.occurrence_id,
                                   "message": f"{where}: the Isnad Flow and the chain of transmission give different narrator IDs "
                                              f"({', '.join(sorted({t[2] for t in targets}))})."})
                    targets = []
                # Mappings that address this mention (looked up first, so that a mapping the file's own
                # ID overrides is recognised as addressing something, and a contradiction is reported).
                hits = [mp for mp in by_record.get(rec.narration_id, []) if mapping_matches(mp, route, m.position, el.name)]
                for mp in hits:
                    mapping_hits[mp.index] += 1
                accepted = [mp for mp in hits if mp.status == "accepted"]
                if targets:
                    against = sorted({mp.id for mp in accepted} - {targets[0][0]})
                    if against:
                        issues.append({"code": "explicit-id-mapping-conflict", "severity": "error", "path": rec.path,
                                       "narration_id": rec.narration_id, "occurrence": route.occurrence_id,
                                       "ids": [targets[0][0], *against],
                                       "message": f"{where}: the narrator ID {targets[0][2]} written in the record contradicts an "
                                                  f"accepted register mapping of the same mention to {', '.join(against)}. "
                                                  "Correct the record or the mapping."})
                    res.id, res.basis = targets[0][0], "explicit-id"
                    res.via_form, res.via_source = el.name, targets[0][1]
                    res.evidence = f"Narrator ID {targets[0][2]} is written in the record's {targets[0][1]}."
                    resolutions[slot] = res
                    continue

                # 2. reviewed occurrence mapping
                if len({mp.id for mp in accepted}) > 1:
                    issues.append({"code": "mapping-conflict", "severity": "error", "path": rec.path,
                                   "narration_id": rec.narration_id, "occurrence": route.occurrence_id,
                                   "message": f"{where}: accepted mappings assign this mention to different narrators "
                                              f"({', '.join(sorted({mp.id for mp in accepted}))})."})
                elif accepted:
                    mp = accepted[0]
                    res.id, res.basis, res.via_form, res.via_source = mp.id, "mapping", el.name, "reviewed occurrence mapping"
                    res.evidence = mp.evidence
                    resolutions[slot] = res
                    continue

                # 3. record-scoped aliases, then 4. unique global aliases
                for basis, lookup in (("scoped-alias", lambda k: reg.scoped_index.get((k, rec.narration_id))),
                                      ("global-alias", lambda k: reg.global_index.get(k))):
                    found = []
                    for form, src in forms:
                        ident_id = lookup(strict_key(form))
                        if ident_id:
                            found.append((ident_id, form, src))
                    distinct_ids = sorted({f[0] for f in found})
                    if len(distinct_ids) > 1:
                        res.reason = ("the forms documented for this mention point to different register identities ("
                                      + "; ".join(f"'{f}' → {i}" for i, f, _ in found) + ")")
                        issues.append({"code": "mention-conflicting-forms", "severity": "warning", "path": rec.path,
                                       "narration_id": rec.narration_id, "occurrence": route.occurrence_id,
                                       "message": f"{where}: {res.reason}. The mention is left unresolved."})
                        break
                    if found:
                        ident_id, form, src = found[0]
                        res.id, res.basis, res.via_form, res.via_source = ident_id, basis, form, src
                        if basis == "scoped-alias":
                            block = reg.scoped_evidence.get((strict_key(form), rec.narration_id, ident_id))
                            res.evidence = (block.evidence if block else "") or reg.identities[ident_id].evidence
                        else:
                            res.evidence = reg.identities[ident_id].evidence
                        break
                if res.id is None:
                    if not res.reason:
                        res.reason = UNRESOLVED_REASONS[name_specificity(el.name)]
                    proposed = [mp for mp in hits if mp.status == "proposed"]
                    cands = [{"id": mp.id, "reason": "proposed occurrence mapping in the register"
                                                     + (f": {mp.evidence}" if mp.evidence else "")} for mp in proposed]
                    arabic = [a for a in (m.arabic, m.listed_arabic) if a]
                    seen = {c["id"] for c in cands}
                    cands += [c for c in _candidates(reg, forms, arabic, rec.narration_id) if c["id"] not in seen]
                    res.candidates = cands[:6]
                resolutions[slot] = res

    # ---- dangling references (register entries that point at nothing) ----
    for mp in reg.mappings:
        if mp.record not in record_ids:
            issues.append({"code": "mapping-dangling-record", "severity": "error", "narration_id": mp.record,
                           "message": f"Register mapping for {mp.describe()} refers to a narration that does not exist."})
        elif mapping_hits[mp.index] == 0:
            issues.append({"code": "mapping-dangling-target", "severity": "error", "narration_id": mp.record,
                           "message": f"Register mapping for {mp.describe()} no longer matches any mention in that record "
                                      "(the route was edited or re-ordered). Update or remove the mapping."})
    stale: dict[str, list[str]] = {}
    for ident in reg.identities.values():
        for block in ident.scoped:
            for record in block.records:
                if record not in record_ids:
                    stale.setdefault(ident.id, []).append(record)
    for ident_id, recs in sorted(stale.items()):
        issues.append({"code": "scoped-alias-stale-record", "severity": "warning", "ids": [ident_id],
                       "message": f"Scoped aliases of {ident_id} list narration IDs that are not in the collection: "
                                  + ", ".join(sorted(set(recs))) + "."})
    return CanonicalResult(resolutions=resolutions, route_keys=route_keys, issues=issues)
