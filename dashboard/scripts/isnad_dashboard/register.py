"""Canonical narrator register: one historical person = one permanent ID.

The register is the version-controlled file
``dashboard/config/narrator_identities.toml``.  It is the *only* place where the
dashboards learn that two differently written names denote the same person.

Resolution of a narrator mention follows a fixed order (see ``canonical.py``):

1. an explicit narrator ID written in the narration file,
2. a reviewed ``[[mapping]]`` for that occurrence (record + position/form),
3. a record-scoped alias (``[[identity.scoped]]``),
4. a unique, evidenced global alias (``name`` / ``aliases``).

Name comparison uses ``strict_key`` only: orthographic conventions (letter case,
apostrophe glyphs, ``b.``/``ibn``, final ``-a``/``-ah``) are ignored, diacritics
are *kept*.  Diacritic-insensitive and Arabic-insensitive keys are used solely
to *suggest* candidates; they never merge anything.

Conflicting accepted aliases, duplicate IDs and dangling references are
reported with severity ``error``; the build refuses to publish while any exists.

An identification that is marked accepted but states no evidence is not applied:
it is treated as proposed (it resolves nothing) and listed for review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import arabic_key, loose_key, short_hash, strict_key

ID_RE = re.compile(r"^N\d{6}$")
ANY_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,31}$")
STATUS_ALIASES = {"accepted": "accepted", "confirmed": "accepted", "proposed": "proposed",
                  "disputed": "disputed"}
BASES = ("profile", "record", "identical-name", "parallel-route", "editorial")
BASIS_LABELS = {
    "profile": "narrator profile in narrators/",
    "record": "documented in the narration records themselves",
    "identical-name": "identical specific name form in every record",
    "parallel-route": "the same route is recorded elsewhere in the collection with the fuller name",
    "editorial": "editorial identification (reasoning stated; awaiting scholarly confirmation)",
}


_FILLER_RE = re.compile(r"[\s.…?!,;:\-–—_*·\"'“”‘’()\[\]]+")
_FILLER_WORDS = {"", "todo", "tbd", "tba", "xxx", "fixme", "evidence", "none", "na"}


def has_evidence(text: str | None) -> bool:
    """True when ``text`` states something (not empty, not a placeholder such as "…" or "TODO")."""
    return _FILLER_RE.sub("", str(text or "")).lower() not in _FILLER_WORDS


def _issue(code: str, severity: str, message: str, **extra) -> dict:
    return {"code": code, "severity": severity, "message": message, **extra}


def _str_list(value) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    out = []
    for item in value:
        text = str(item).strip() if isinstance(item, (str, int)) else ""
        if text and text not in out:
            out.append(text)
    return out


@dataclass
class ScopedAlias:
    forms: list[str]
    records: list[str]
    status: str
    basis: str
    evidence: str

    def keys(self) -> set[str]:
        return {strict_key(f) for f in self.forms}


@dataclass
class CanonicalIdentity:
    id: str
    name: str
    index: int
    arabic: str | None = None
    full_name: str | None = None
    death: str | None = None
    status: str = "accepted"
    basis: str = "editorial"
    provenance: str = ""
    evidence: str = ""
    note: str = ""
    aliases: list[str] = field(default_factory=list)          # global aliases (besides ``name``)
    arabic_aliases: list[str] = field(default_factory=list)
    former_ids: list[str] = field(default_factory=list)
    scoped: list[ScopedAlias] = field(default_factory=list)
    name_is_alias: bool = True
    explicit_id: bool = True
    global_evidenced: bool = True      # False: accepted, but no evidence is stated for the global aliases

    @property
    def global_status(self) -> str:
        """Standing of the global aliases: an accepted identity without evidence resolves nothing."""
        return "proposed" if (self.status == "accepted" and not self.global_evidenced) else self.status

    def global_forms(self) -> list[str]:
        forms = ([self.name] if self.name_is_alias else []) + list(self.aliases)
        if self.full_name and self.name_is_alias:
            forms.append(self.full_name)
        out, seen = [], set()
        for f in forms:
            key = strict_key(f)
            if key and key not in seen:
                seen.add(key)
                out.append(f)
        return out

    def all_forms(self) -> list[str]:
        forms = [self.name] + ([self.full_name] if self.full_name else []) + list(self.aliases)
        for block in self.scoped:
            forms.extend(block.forms)
        out, seen = [], set()
        for f in forms:
            key = strict_key(f)
            if key and key not in seen:
                seen.add(key)
                out.append(f)
        return out

    def arabic_forms(self) -> list[str]:
        out = []
        for a in ([self.arabic] if self.arabic else []) + list(self.arabic_aliases):
            if a and a not in out:
                out.append(a)
        return out


@dataclass
class Mapping:
    index: int
    record: str
    id: str
    route: str | None = None
    position: int | None = None          # 1-based position in the flow line
    form: str | None = None
    status: str = "accepted"
    evidence: str = ""

    def describe(self) -> str:
        parts = [self.record]
        if self.route:
            parts.append(f"route {self.route}")
        if self.position:
            parts.append(f"position {self.position}")
        if self.form:
            parts.append(f"form '{self.form}'")
        return ", ".join(parts)


@dataclass
class DistinctRule:
    ids: list[str]
    forms: list[str]
    evidence: str


@dataclass
class CanonicalRegister:
    identities: dict[str, CanonicalIdentity] = field(default_factory=dict)
    mappings: list[Mapping] = field(default_factory=list)
    distinct: list[DistinctRule] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    former: dict[str, str] = field(default_factory=dict)                     # retired id -> current id
    global_index: dict[str, str] = field(default_factory=dict)               # strict key -> id (accepted)
    global_proposed: dict[str, list[str]] = field(default_factory=dict)      # strict key -> ids (proposed)
    scoped_index: dict[tuple[str, str], str] = field(default_factory=dict)   # (key, record) -> id (accepted)
    scoped_proposed: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    scoped_evidence: dict[tuple[str, str, str], ScopedAlias] = field(default_factory=dict)
    loose_index: dict[str, set[str]] = field(default_factory=dict)           # loose key -> ids (suggestions)
    arabic_index: dict[str, set[str]] = field(default_factory=dict)          # arabic key -> ids (suggestions)
    scoped_form_index: dict[str, dict[str, set[str]]] = field(default_factory=dict)  # key -> id -> records
    possible_duplicates: list[tuple[list[str], str]] = field(default_factory=list)   # (ids, note): review only

    def resolve_id(self, ident: str | None) -> str | None:
        """Current ID for ``ident`` (follows ``former_ids``); None when unknown."""
        if not ident:
            return None
        if ident in self.identities:
            return ident
        return self.former.get(ident)

    def errors(self) -> list[dict]:
        return [i for i in self.issues if i["severity"] == "error"]

    def are_distinct(self, a: str, b: str) -> DistinctRule | None:
        for rule in self.distinct:
            if a in rule.ids and b in rule.ids:
                return rule
        return None

    def accepted(self) -> list[CanonicalIdentity]:
        return [i for i in self.identities.values() if i.status == "accepted"]


def load_canonical_register(data: dict | None) -> CanonicalRegister:
    """Read and validate the register (never raises: problems become issues)."""
    reg = CanonicalRegister()
    if not data:
        return reg

    # ------------------------------------------------------------------ identities
    for idx, raw in enumerate(data.get("identity") or []):
        if not isinstance(raw, dict):
            reg.issues.append(_issue("register-malformed", "error", f"Register identity #{idx + 1} is not a table."))
            continue
        name = str(raw.get("name") or "").strip()
        aliases = _str_list(raw.get("aliases"))
        label = name or (aliases[0] if aliases else f"#{idx + 1}")
        status_raw = str(raw.get("status") or "accepted").strip().lower()
        status = STATUS_ALIASES.get(status_raw)
        if status is None:
            reg.issues.append(_issue("register-bad-status", "error",
                                     f"Register identity #{idx + 1} ('{label}') has unknown status '{status_raw}'."))
            continue
        if not name and not aliases:
            reg.issues.append(_issue("register-empty", "error", f"Register identity #{idx + 1} has no name or aliases."))
            continue
        if not name:
            name = aliases[0]
        rid = str(raw.get("id") or "").strip()
        explicit = bool(rid)
        if not rid:
            rid = f"R-{short_hash(strict_key(name), 8)}"
            reg.issues.append(_issue("register-no-id", "info",
                                     f"Register identity '{name}' has no permanent ID; the generated ID {rid} is used.",
                                     ids=[rid]))
        elif not ANY_ID_RE.match(rid):
            reg.issues.append(_issue("register-bad-id", "error",
                                     f"Register identity '{name}' has a malformed ID '{rid}'."))
            continue
        if rid in reg.identities:
            reg.issues.append(_issue("register-duplicate-id", "error",
                                     f"Narrator ID {rid} is used by two register identities "
                                     f"('{reg.identities[rid].name}' and '{name}'). One person = one ID; one ID = one person.",
                                     ids=[rid]))
            continue
        basis = str(raw.get("basis") or ("editorial" if explicit else "editorial")).strip().lower()
        if basis not in BASES:
            reg.issues.append(_issue("register-bad-basis", "warning",
                                     f"Register identity {rid} has unknown basis '{basis}' (treated as 'editorial').", ids=[rid]))
            basis = "editorial"
        ident = CanonicalIdentity(
            id=rid, name=name, index=idx, arabic=(str(raw.get("arabic") or "").strip() or None),
            full_name=(str(raw.get("full_name") or "").strip() or None),
            death=(str(raw.get("death") or "").strip() or None), status=status, basis=basis,
            provenance=str(raw.get("provenance") or "").strip(), evidence=str(raw.get("evidence") or "").strip(),
            note=str(raw.get("note") or "").strip(), aliases=[a for a in aliases if strict_key(a) != strict_key(name)],
            arabic_aliases=_str_list(raw.get("arabic_aliases")), former_ids=_str_list(raw.get("former_ids")),
            name_is_alias=raw.get("name_is_alias", True) is not False, explicit_id=explicit,
        )
        # Legacy form: ``records`` on the identity scopes every listed form to those records.
        legacy_records = _str_list(raw.get("records"))
        if legacy_records:
            l_status = status
            if status == "accepted" and not has_evidence(ident.evidence):
                l_status = "proposed"
                reg.issues.append(_issue(
                    "register-no-evidence", "warning",
                    f"{rid} ('{name}') is marked accepted for {', '.join(legacy_records)} but states no evidence; "
                    "it is treated as proposed (it resolves nothing) until the evidence is written.",
                    ids=[rid], records=legacy_records))
            ident.scoped.append(ScopedAlias(forms=[name] + ident.aliases, records=legacy_records, status=l_status,
                                            basis=basis, evidence=ident.evidence))
            ident.aliases, ident.name_is_alias = [], False
        if status == "accepted" and ident.global_forms() and not has_evidence(ident.evidence):
            ident.global_evidenced = False
            reg.issues.append(_issue(
                "register-no-evidence", "warning",
                f"{rid} ('{name}') is marked accepted but states no evidence; its name and global aliases are "
                "treated as proposed (they resolve nothing) until the evidence is written.", ids=[rid]))
        for s_idx, block in enumerate(raw.get("scoped") or []):
            if not isinstance(block, dict):
                continue
            forms = _str_list(block.get("forms"))
            records = _str_list(block.get("records"))
            if not forms or not records:
                reg.issues.append(_issue("register-scoped-empty", "error",
                                         f"Scoped alias #{s_idx + 1} of {rid} needs both 'forms' and 'records'.", ids=[rid]))
                continue
            s_status = STATUS_ALIASES.get(str(block.get("status") or status).strip().lower())
            if s_status is None:
                reg.issues.append(_issue("register-bad-status", "error",
                                         f"Scoped alias #{s_idx + 1} of {rid} has an unknown status.", ids=[rid]))
                continue
            if status != "accepted" and s_status == "accepted":
                s_status = status          # an alias cannot be more settled than its identity
            s_basis = str(block.get("basis") or basis).strip().lower()
            s_evidence = str(block.get("evidence") or "").strip()
            if s_status == "accepted" and not has_evidence(s_evidence) and not has_evidence(ident.evidence):
                s_status = "proposed"
                reg.issues.append(_issue(
                    "register-no-evidence", "warning",
                    f"Scoped alias #{s_idx + 1} of {rid} ({', '.join(forms)} in {', '.join(records)}) is marked accepted "
                    "but states no evidence; it is treated as proposed (it resolves nothing) until the evidence is written.",
                    ids=[rid], records=records))
            ident.scoped.append(ScopedAlias(forms=forms, records=records, status=s_status,
                                            basis=s_basis if s_basis in BASES else "editorial",
                                            evidence=s_evidence if has_evidence(s_evidence) else ""))
        reg.identities[rid] = ident

    # ------------------------------------------------------------------ former IDs
    for ident in reg.identities.values():
        for old in ident.former_ids:
            if old in reg.identities:
                reg.issues.append(_issue("register-former-id-active", "error",
                                         f"{ident.id} lists {old} as a former ID, but {old} is still an active identity "
                                         f"('{reg.identities[old].name}').", ids=[ident.id, old]))
            elif old in reg.former and reg.former[old] != ident.id:
                reg.issues.append(_issue("register-former-id-conflict", "error",
                                         f"Former ID {old} is claimed by both {reg.former[old]} and {ident.id}.",
                                         ids=[ident.id, reg.former[old]]))
            else:
                reg.former[old] = ident.id

    # ------------------------------------------------------------------ alias indexes
    for ident in reg.identities.values():
        for form in ident.global_forms():
            key = strict_key(form)
            if ident.global_status == "accepted":
                other = reg.global_index.get(key)
                if other and other != ident.id:
                    reg.issues.append(_issue(
                        "register-conflicting-alias", "error",
                        f"Name form '{form}' is an accepted global alias of both {other} "
                        f"('{reg.identities[other].name}') and {ident.id} ('{ident.name}'). "
                        "A global alias must denote exactly one person; scope it to records or resolve the conflict.",
                        ids=[other, ident.id], form=form))
                else:
                    reg.global_index[key] = ident.id
            elif ident.global_status == "proposed":
                reg.global_proposed.setdefault(key, [])
                if ident.id not in reg.global_proposed[key]:
                    reg.global_proposed[key].append(ident.id)
        for block in ident.scoped:
            for form in block.forms:
                key = strict_key(form)
                reg.scoped_form_index.setdefault(key, {}).setdefault(ident.id, set()).update(block.records)
                for record in block.records:
                    slot = (key, record)
                    reg.scoped_evidence[(key, record, ident.id)] = block
                    if block.status == "accepted" and ident.status == "accepted":
                        other = reg.scoped_index.get(slot)
                        if other and other != ident.id:
                            reg.issues.append(_issue(
                                "register-conflicting-scoped-alias", "error",
                                f"In record {record} the form '{form}' is an accepted alias of both {other} "
                                f"('{reg.identities[other].name}') and {ident.id} ('{ident.name}').",
                                ids=[other, ident.id], form=form, record=record))
                        else:
                            reg.scoped_index[slot] = ident.id
                    elif block.status == "proposed" or ident.status == "proposed":
                        reg.scoped_proposed.setdefault(slot, [])
                        if ident.id not in reg.scoped_proposed[slot]:
                            reg.scoped_proposed[slot].append(ident.id)
        if ident.status in {"accepted", "proposed"}:
            for form in ident.all_forms():
                reg.loose_index.setdefault(loose_key(form), set()).add(ident.id)
            for a in ident.arabic_forms():
                key = arabic_key(a)
                if key:
                    reg.arabic_index.setdefault(key, set()).add(ident.id)

    # ------------------------------------------------------------------ mappings
    for idx, raw in enumerate(data.get("mapping") or []):
        if not isinstance(raw, dict):
            continue
        record = str(raw.get("record") or "").strip()
        target = str(raw.get("id") or "").strip()
        status = STATUS_ALIASES.get(str(raw.get("status") or "accepted").strip().lower())
        position = raw.get("position")
        form = str(raw.get("form") or "").strip() or None
        route = str(raw.get("route") or "").strip() or None
        label = f"Mapping #{idx + 1} ({record or 'no record'})"
        if not record or not target:
            reg.issues.append(_issue("mapping-malformed", "error", f"{label} needs both 'record' and 'id'."))
            continue
        if status is None:
            reg.issues.append(_issue("mapping-malformed", "error", f"{label} has an unknown status."))
            continue
        if position is not None and (not isinstance(position, int) or isinstance(position, bool) or position < 1):
            reg.issues.append(_issue("mapping-malformed", "error", f"{label}: 'position' must be a positive integer."))
            continue
        if position is None and not form:
            reg.issues.append(_issue("mapping-malformed", "error", f"{label} needs a 'position' or a 'form'."))
            continue
        current = reg.resolve_id(target)
        if current is None:
            reg.issues.append(_issue("mapping-dangling-id", "error",
                                     f"{label} refers to narrator ID {target}, which is not in the register.", ids=[target]))
            continue
        evidence = str(raw.get("evidence") or "").strip()
        if status == "accepted" and not has_evidence(evidence):
            status, evidence = "proposed", ""
            reg.issues.append(_issue(
                "mapping-no-evidence", "warning",
                f"{label} is marked accepted but states no evidence; it is treated as proposed (it resolves nothing) "
                "until the evidence is written.", ids=[current], records=[record]))
        reg.mappings.append(Mapping(index=idx, record=record, id=current, route=route, position=position,
                                    form=form, status=status, evidence=evidence))

    # ------------------------------------------------------------------ distinct-person rules
    for idx, raw in enumerate(data.get("distinct") or []):
        if not isinstance(raw, dict):
            continue
        ids = _str_list(raw.get("ids"))
        forms = _str_list(raw.get("forms"))
        resolved = []
        for i in ids:
            current = reg.resolve_id(i)
            if current is None:
                reg.issues.append(_issue("distinct-dangling-id", "error",
                                         f"Distinct-person rule #{idx + 1} refers to narrator ID {i}, which is not in the register.",
                                         ids=[i]))
            elif current not in resolved:
                resolved.append(current)
        if len(resolved) < 2 and len(forms) < 2:
            if not ids and not forms:
                reg.issues.append(_issue("distinct-malformed", "warning",
                                         f"Distinct-person rule #{idx + 1} needs at least two 'ids' or two 'forms'."))
            continue
        reg.distinct.append(DistinctRule(ids=resolved, forms=forms, evidence=str(raw.get("evidence") or "").strip()))

    # ------------------------------------------------------------------ possible duplicates (review notes)
    for idx, raw in enumerate(data.get("possible_duplicate") or []):
        if not isinstance(raw, dict):
            continue
        resolved = []
        for i in _str_list(raw.get("ids")):
            current = reg.resolve_id(i)
            if current is None:
                reg.issues.append(_issue("possible-duplicate-dangling-id", "error",
                                         f"Possible-duplicate note #{idx + 1} refers to narrator ID {i}, which is not in the register.",
                                         ids=[i]))
            elif current not in resolved:
                resolved.append(current)
        if len(resolved) >= 2:
            reg.possible_duplicates.append((resolved, str(raw.get("note") or "").strip()))
    return reg


def legacy_register(reg: CanonicalRegister):
    """Expose the canonical register to the original (name-based) resolver.

    Accepted identities and aliases act as that resolver's "confirmed" register
    entries, proposed ones as its "proposed" entries, so both dashboards share one
    register.
    """
    from .identity import Register, RegisterEntry      # local import: avoids an import cycle

    legacy = Register(issues=[i for i in reg.issues if i["severity"] in {"error", "warning"}])
    n = 0
    for ident in sorted(reg.identities.values(), key=lambda i: i.index):
        if ident.status == "disputed":
            continue
        status = "confirmed" if ident.status == "accepted" else "proposed"
        forms = ident.global_forms()
        if forms:
            legacy.entries.append(RegisterEntry(index=n, reg_id=ident.id, name=ident.name, arabic=ident.arabic,
                                                forms=forms, records=[],
                                                status="confirmed" if ident.global_status == "accepted" else "proposed",
                                                evidence=ident.evidence))
            n += 1
        for block in ident.scoped:
            if block.status == "disputed":
                continue
            b_status = "confirmed" if (block.status == "accepted" and status == "confirmed") else "proposed"
            legacy.entries.append(RegisterEntry(index=n, reg_id=ident.id, name=ident.name, arabic=ident.arabic,
                                                forms=list(block.forms), records=list(block.records),
                                                status=b_status, evidence=block.evidence or ident.evidence))
            n += 1
    for rule in reg.distinct:
        if len(rule.forms) >= 2:
            legacy.distinct.append(({strict_key(f) for f in rule.forms}, rule.evidence))
        for i, a in enumerate(rule.ids):
            for b in rule.ids[i + 1:]:
                keys = {strict_key(f) for f in reg.identities[a].all_forms()} | \
                       {strict_key(f) for f in reg.identities[b].all_forms()}
                legacy.distinct.append((keys, rule.evidence))
    return legacy
