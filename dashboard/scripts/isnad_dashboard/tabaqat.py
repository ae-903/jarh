"""Assembly of the Tabaqat dashboard datasets.

Three datasets are produced next to the existing ones and listed in the same
manifest:

``tabaqat.json``           scheme, narrators (one row per canonical person),
                           routes with route-specific transmission levels,
                           documentary records, supplementary annotations and
                           unresolved mentions;
``tabaqat_profiles.json``  the parsed narrator profiles (loaded when a profile
                           drawer is opened);
``tabaqat_review.json``    review queues and the file inventory.

Units that are never mixed up here:

* a **documentary record** is one narration file; supplementary lists annotate
  records and never add to their number;
* a **route** is one recorded chain of a record; a route reproduced from another
  record ("borrowed") is shown and labelled but is not independent evidence;
* a **mention** is one name at one position of one route;
* a **person** is one accepted canonical ID of the narrator register – aliases
  never add people, and unresolved mentions are not people.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from .annotations import AnnotationSet
from .canonical import CanonicalResult
from .inventory import Inventory
from .levels import STATUS_LABELS, compute_levels
from .profiles import ProfileSet
from .register import BASIS_LABELS, CanonicalRegister
from .schemes import (ASSERTION_BASIS_LABELS, ASSERTION_STATUS_LABELS, IDENTIFICATION_LABELS,
                      LOOKUP_RESULT_LABELS, TabaqatConfig)
from .text import arabic_key, content_tokens, loose_key, profile_compatible

TABAQAT_SCHEMA_VERSION = 1


def branch_label(text: str) -> str:
    """Branch label of a recorded route, worded for the Tabaqat dashboard.

    The narration parser numbers the places of a recorded chain and calls them
    "levels" ("level 2: branch 1 of 2").  On the Tabaqat dashboard a *level* is
    always the distance from the anchor, so the parser's place number is called
    a position here.
    """
    return re.sub(r"^level (\d+):", r"position \1 of the recorded chain:", text)


STATE_LABELS = {
    "assigned": "ṭabaqa assigned (source quoted and checked)",
    "proposed": "proposed (awaiting confirmation)",
    "disputed": "disputed",
    "ambiguous": "several entries could be meant (not decided)",
    "no-statement": "entry found, but it states no generation",
    "no-entry": "no entry found in the scheme's source",
    "awaiting": "not yet looked up",
}
# States in which the researcher still owes a decision or a lookup …
AWAITING_STATES = ("proposed", "disputed", "ambiguous", "awaiting")
# … and states in which the lookup is done and the scheme's source gives no generation.
SOURCE_SILENT_STATES = ("no-statement", "no-entry")
RESEARCH_LABELS = {
    "researched": "profile with research entries",
    "profile-empty": "profile opened, research not yet written",
    "no-profile": "no profile yet",
}
QUEUE_LABELS = {
    "blocking": "Blocking errors",
    "unresolved": "Unresolved mentions",
    "duplicates": "Candidate duplicates",
    "identity": "Identifications to confirm",
    "conflicts": "Conflicting mappings and classifications",
    "classification": "Ṭabaqa classification",
    "generations": "Generation order along routes",
    "routes": "Broken and incomplete routes",
    "annotations": "Supplementary annotations",
    "files": "Files and formats",
    "profiles": "Narrator profiles",
    "notes": "Editorial notes and name discrepancies",
}


@dataclass
class TabaqatResult:
    datasets: dict
    issues: list[dict] = field(default_factory=list)
    manifest_counts: dict = field(default_factory=dict)


def candidate_duplicates(reg: CanonicalRegister) -> list[dict]:
    """Pairs of register identities whose names could denote one person.

    Used only to fill a review queue – nothing is ever merged from it.  Scoped
    short forms are ignored: a form such as "Sufyān" is legitimately used for
    different people in different records.
    """
    by_loose: dict[str, set[str]] = defaultdict(set)
    by_arabic: dict[str, set[str]] = defaultdict(set)
    names: dict[str, list[str]] = {}
    for ident in reg.identities.values():
        forms = [f for f in dict.fromkeys([ident.name, ident.full_name, *ident.global_forms()]) if f]
        names[ident.id] = [f for f in dict.fromkeys([ident.name, ident.full_name]) if f]
        for f in forms:
            key = loose_key(f)
            if key:
                by_loose[key].add(ident.id)
        for a in ident.arabic_forms():
            key = arabic_key(a)
            if key:
                by_arabic[key].add(ident.id)
    reasons: dict[tuple[str, str], list[str]] = defaultdict(list)
    for index, text in ((by_loose, "the same name form apart from diacritics"),
                        (by_arabic, "the same Arabic name form")):
        for ids in index.values():
            for a, b in combinations(sorted(ids), 2):
                if text not in reasons[(a, b)]:
                    reasons[(a, b)].append(text)
    ids = sorted(reg.identities)
    for a, b in combinations(ids, 2):
        for x in names[a]:
            for y in names[b]:
                if len(content_tokens(x)) >= 2 and len(content_tokens(y)) >= 2 and (
                        profile_compatible(x, y) or profile_compatible(y, x)):
                    text = "one name is a shorter form compatible with the other"
                    if text not in reasons[(a, b)]:
                        reasons[(a, b)].append(text)
    noted = {}
    for pair_ids, note in reg.possible_duplicates:
        for a, b in combinations(sorted(pair_ids), 2):
            noted[(a, b)] = note
            reasons.setdefault((a, b), [])
    out = []
    for (a, b), why in sorted(reasons.items()):
        if a not in reg.identities or b not in reg.identities:
            continue
        rule = reg.are_distinct(a, b)
        state = "distinct" if rule else ("noted" if (a, b) in noted else "open")
        out.append({"ids": [a, b], "names": [reg.identities[a].name, reg.identities[b].name], "reasons": why,
                    "state": state, "note": noted.get((a, b), ""), "rule": rule.evidence if rule else ""})
    return out


def _display_titles(sources: dict, members: dict[str, list[str]]) -> list[dict]:
    rows = []
    titles = Counter(src.title for src in sources.values())
    for sid, src in sorted(sources.items()):
        title = src.title if titles[src.title] == 1 or not src.compiler else f"{src.title} ({src.compiler})"
        rows.append({"id": sid, "title": title, "arabic_title": src.arabic_title, "compiler": src.compiler,
                     "n_records": len(members.get(sid, []))})
    return rows


def build_tabaqat(records, occs, record_source: dict[str, str], sources: dict, reg: CanonicalRegister,
                  canon: CanonicalResult, cfg: TabaqatConfig, profiles: ProfileSet, annotations: AnnotationSet,
                  inventory: Inventory, extra_issues: list[dict] | None = None) -> TabaqatResult:
    issues: list[dict] = []
    anchor = cfg.anchor if cfg.anchor in reg.identities else None
    anchor_name = reg.identities[anchor].name if anchor else "the anchor"
    anchor_short = anchor_name.split(" bint ")[0].split(" ibn ")[0] if anchor else anchor_name
    scheme = cfg.schemes.get(cfg.default_scheme) if cfg.default_scheme else None

    # ------------------------------------------------------------------ annotations by route
    ann_by_route: dict[str, list[dict]] = defaultdict(list)
    ann_by_record: dict[str, list[str]] = defaultdict(list)
    for ann in annotations.annotations:
        if ann.status != "unknown-narration":
            ann_by_record[ann.narration_id].append(ann.id)
        for t in ann.targets:
            ann_by_route[t.occurrence_id].append({"a": ann.id, "t": ann.type, "scope": t.scope,
                                                  "from": t.from_pos, "to": t.to_pos})

    # ------------------------------------------------------------------ routes and per-person tallies
    def blank() -> dict:
        return {"mentions": 0, "routes": set(), "records": set(), "sources": set(), "borrowed": set(),
                "lv": Counter(), "lv_min": Counter(), "lv_none": Counter(), "lv_borrowed": Counter(),
                "forms": Counter(), "form_basis": {}, "arabic": Counter(),
                "teachers": defaultdict(lambda: {"n": 0, "records": set()}),
                "students": defaultdict(lambda: {"n": 0, "records": set()}),
                "broken": defaultdict(lambda: {"records": set(), "ann": set()}),
                "cites": defaultdict(set), "cited_by": defaultdict(set), "compiler": 0}

    agg: dict[str, dict] = defaultdict(blank)
    edges: dict[tuple[str, str], dict] = {}      # (student, teacher) -> records / annotated breaks
    route_rows: list[dict] = []
    unresolved: list[dict] = []
    route_status = Counter()
    mention_counts = Counter({"resolved": 0, "unresolved": 0, "placeholder": 0})
    for o in occs:
        route, rec = o.route, o.record
        oid = route.occurrence_id
        res = [canon.resolutions[(oid, m.position)] for m in route.mentions]
        ids = [r.id for r in res]
        breaks = annotations.breaks_for(oid)
        lv = compute_levels(route, ids, anchor, breaks, anchor_short)
        borrowed = "borrowed-chain" in route.flags or bool(route.borrowed_from)
        independent = bool(o.counted)
        broken_edges: dict[tuple[int, int], list[str]] = defaultdict(list)
        for f, t, ann_id in breaks:
            if f is not None and t is not None:
                broken_edges[(f, t)].append(ann_id)
        n = len(route.mentions)
        transmitters = [i for i in range(n) if lv.positions[i].status not in {"placeholder", "source-side"}
                        and i != lv.anchor_pos]
        if not lv.anchored:
            status = "unanchored"
        elif all(lv.positions[i].status == "exact" for i in transmitters):
            status = "exact"
        else:
            status = "partial"
        route_status[status] += 1
        m_rows = []
        for i, (m, r) in enumerate(zip(route.mentions, res)):
            pl = lv.positions[i]
            kind = m.element.kind
            mention_counts["resolved" if r.id else ("unresolved" if kind == "narrator" else "placeholder")] += 1
            row = {"n": m.element.name, "k": kind, "id": r.id, "ar": m.arabic or m.listed_arabic,
                   "lv": pl.level, "ls": pl.status, "min": pl.at_least, "why": pl.cause, "res": r.basis,
                   "via": r.via_form if r.via_form and r.via_form != m.element.name else None,
                   "role": m.role, "no": m.element.notes}
            m_rows.append(row)
            if r.id:
                a = agg[r.id]
                a["mentions"] += 1
                a["forms"][m.element.name] += 1
                a["form_basis"].setdefault(m.element.name, r.basis)
                if m.arabic or m.listed_arabic:
                    a["arabic"][m.arabic or m.listed_arabic] += 1
                if m.role == "compiler-side" and i == 0:
                    a["compiler"] += 1
                if independent:
                    a["routes"].add(oid)
                    a["records"].add(rec.narration_id)
                    a["sources"].add(o.source_id)
                    if pl.status in {"exact", "anchor"}:
                        a["lv"][pl.level] += 1
                    elif pl.at_least is not None:
                        a["lv_min"][pl.at_least] += 1
                    else:
                        a["lv_none"][pl.status] += 1
                else:
                    a["borrowed"].add(rec.narration_id)
                    if pl.status in {"exact", "anchor"}:
                        a["lv_borrowed"][pl.level] += 1
            elif kind == "narrator":
                unresolved.append({
                    "route": oid, "key": canon.route_keys.get(oid, oid), "pos": i, "nid": rec.narration_id,
                    "path": rec.path, "line": route.line_no, "form": m.element.name,
                    "arabic": m.arabic or m.listed_arabic, "reason": r.reason,
                    "candidates": [{"id": c["id"], "name": reg.identities[c["id"]].name, "reason": c["reason"]}
                                   for c in r.candidates if c.get("id") in reg.identities],
                    "lv": pl.level, "ls": pl.status, "min": pl.at_least,
                    "prev": route.mentions[i - 1].element.name if i else None,
                    "next": route.mentions[i + 1].element.name if i + 1 < n else None})
        if independent:
            for i in range(n - 1):
                a_id, b_id = ids[i], ids[i + 1]
                if not a_id or not b_id or a_id == b_id:
                    continue
                if o.links[i] != "~":
                    e = edges.setdefault((a_id, b_id), {"records": set(), "broken": set()})
                    e["records"].add(rec.narration_id)
                    if (i, i + 1) in broken_edges:
                        e["broken"].add(rec.narration_id)
                if (i, i + 1) in broken_edges:
                    agg[a_id]["broken"][b_id]["records"].add(rec.narration_id)
                    agg[a_id]["broken"][b_id]["ann"].update(broken_edges[(i, i + 1)])
                    agg[b_id]["broken"][a_id]["records"].add(rec.narration_id)
                    agg[b_id]["broken"][a_id]["ann"].update(broken_edges[(i, i + 1)])
                elif o.links[i] == "~":
                    agg[a_id]["cites"][b_id].add(rec.narration_id)
                    agg[b_id]["cited_by"][a_id].add(rec.narration_id)
                else:
                    agg[a_id]["teachers"][b_id]["n"] += 1
                    agg[a_id]["teachers"][b_id]["records"].add(rec.narration_id)
                    agg[b_id]["students"][a_id]["n"] += 1
                    agg[b_id]["students"][a_id]["records"].add(rec.narration_id)
        route_rows.append({
            "id": oid, "key": canon.route_keys.get(oid, oid), "nid": rec.narration_id, "path": rec.path,
            "src": o.source_id, "route": route.route_no, "label": route.label,
            "branch": [branch_label(b) for b in route.branch],
            "flags": sorted(route.flags), "notes": route.notes, "line": route.line_no,
            "independent": independent, "excluded": o.excluded_reason, "borrowed": borrowed,
            "borrowed_from": list(route.borrowed_from or []), "anchored": lv.anchored, "anchor_pos": lv.anchor_pos,
            "status": status, "note": lv.note, "links": o.links, "m": m_rows,
            "ann": sorted(ann_by_route.get(oid, []), key=lambda x: (x["a"], x["to"] or -1)),
            "repeated": {k: v for k, v in sorted(lv.repeated.items())},
            "en": route.english_line, "arabic": route.arabic_line})

    # ------------------------------------------------------------------ narrators (one row per person)
    def relation(table: dict) -> list[dict]:
        rows = [{"id": k, "n": v["n"], "records": sorted(v["records"])} for k, v in table.items()]
        return sorted(rows, key=lambda r: (-r["n"], r["id"]))

    narrator_rows = []
    state_counts = Counter()
    for ident in sorted(reg.identities.values(), key=lambda i: i.id):
        a = agg.get(ident.id)
        occurs = bool(a and a["mentions"])
        prof = profiles.profiles.get(ident.id)
        state, chosen = cfg.state(ident.id)
        research = "no-profile" if prof is None else ("researched" if prof.state == "content" else "profile-empty")
        a = a or blank()
        row = {
            "id": ident.id, "name": ident.name, "full_name": ident.full_name, "arabic": ident.arabic,
            "aliases": list(ident.aliases), "arabic_aliases": list(ident.arabic_aliases),
            "death": ident.death or (prof.death if prof else None),
            "identity": {"status": ident.status, "basis": ident.basis,
                         "basis_label": BASIS_LABELS.get(ident.basis, ident.basis), "evidence": ident.evidence,
                         "note": ident.note, "former_ids": list(ident.former_ids)},
            "scoped": [{"forms": s.forms, "records": s.records, "status": s.status, "basis": s.basis,
                        "evidence": s.evidence} for s in ident.scoped],
            "forms": [{"form": f, "n": c, "basis": a["form_basis"].get(f)}
                      for f, c in sorted(a["forms"].items(), key=lambda x: (-x[1], x[0]))],
            "arabic_forms": [f for f, _ in sorted(a["arabic"].items(), key=lambda x: (-x[1], x[0]))],
            "occurs": occurs, "is_anchor": ident.id == anchor,
            "state": state, "tabaqa": chosen.tabaqa if chosen and state == "assigned" else None,
            "tabaqa_proposed": chosen.tabaqa if chosen and state in {"proposed", "disputed"} else None,
            "sub_rank": (chosen.to_dict()["sub_rank"] if chosen else None),
            "assertions": [x.to_dict() for x in cfg.assertions.get(ident.id, [])],
            "lookups": [x.to_dict() for x in cfg.lookups.get(ident.id, [])],
            "levels": sorted(a["lv"]), "lv": {str(k): v for k, v in sorted(a["lv"].items())},
            "lv_min": {str(k): v for k, v in sorted(a["lv_min"].items())},
            "lv_none": dict(sorted(a["lv_none"].items())),
            "lv_borrowed": {str(k): v for k, v in sorted(a["lv_borrowed"].items())},
            "n_mentions": a["mentions"], "n_routes": len(a["routes"]), "n_records": len(a["records"]),
            "records": sorted(a["records"]), "sources": sorted(a["sources"]),
            "borrowed_records": sorted(a["borrowed"] - a["records"]), "compiler_of": a["compiler"],
            "teachers": relation(a["teachers"]), "students": relation(a["students"]),
            "broken_links": sorted(({"id": k, "records": sorted(v["records"]), "ann": sorted(v["ann"])}
                                    for k, v in a["broken"].items()), key=lambda r: r["id"]),
            "cites": sorted(({"id": k, "records": sorted(v)} for k, v in a["cites"].items()), key=lambda r: r["id"]),
            "cited_by": sorted(({"id": k, "records": sorted(v)} for k, v in a["cited_by"].items()),
                               key=lambda r: r["id"]),
            "research": research,
            "profile": None if prof is None else {"state": prof.state, "entries": len(prof.entries), "path": prof.path,
                                                  "layout": prof.layout, "heading": prof.heading},
        }
        narrator_rows.append(row)
        if occurs and ident.status == "accepted":
            state_counts[state] += 1
    population = [r for r in narrator_rows if r["occurs"] and r["identity"]["status"] == "accepted"]

    # ------------------------------------------------------------------ records and sources
    routes_by_record: dict[str, list[str]] = defaultdict(list)
    for o in occs:
        routes_by_record[o.record.path].append(o.route.occurrence_id)
    members: dict[str, list[str]] = defaultdict(list)
    record_rows = []
    for rec in records:
        members[record_source[rec.path]].append(rec.narration_id)
        record_rows.append({"id": rec.narration_id, "path": rec.path, "title": rec.title,
                            "src": record_source[rec.path], "routes": routes_by_record.get(rec.path, []),
                            "ann": sorted(ann_by_record.get(rec.narration_id, []))})
    source_rows = _display_titles(sources, members)

    # ------------------------------------------------------------------ scheme
    scheme_out = None
    if scheme is not None:
        counts = Counter(r["tabaqa"] for r in population if r["tabaqa"] is not None)
        scheme_out = {**scheme.data, "id": scheme.id, "title": scheme.title, "companions": scheme.companions,
                      "tabaqat": [{**t, "narrators": counts.get(n, 0)} for n, t in sorted(scheme.tabaqat.items())]}
    other_schemes = [{**s.data, "id": s.id, "title": s.title, "companions": s.companions,
                      "tabaqat": [dict(t) for _, t in sorted(s.tabaqat.items())]}
                     for sid, s in sorted(cfg.schemes.items()) if scheme is None or sid != scheme.id]

    # ------------------------------------------------------------------ issues raised here
    reg_profile_ids = {i.id for i in reg.identities.values()}
    for nid, prof in sorted(profiles.profiles.items()):
        if nid not in reg_profile_ids:
            issues.append({"code": "profile-not-in-register", "severity": "warning", "category": "needs-review",
                           "path": prof.path, "ids": [nid],
                           "message": f"{prof.path}: narrator ID {nid} has a profile but no [[identity]] in "
                                      "dashboard/config/narrator_identities.toml, so the profile is not linked to "
                                      "any chain."})
        elif prof.state == "empty":
            issues.append({"code": "profile-awaiting-research", "severity": "info", "category": "needs-review",
                           "path": prof.path, "ids": [nid],
                           "message": f"{prof.path}: the profile of {reg.identities[nid].name} is empty "
                                      "(awaiting research)."})
        if nid in reg.identities and not (agg.get(nid) and agg[nid]["mentions"]):
            issues.append({"code": "profile-without-occurrence", "severity": "info", "category": "needs-review",
                           "path": prof.path, "ids": [nid],
                           "message": f"{reg.identities[nid].name} ({nid}) has a profile but does not occur in any "
                                      "recorded route."})
    for ident in sorted(reg.identities.values(), key=lambda i: i.id):
        if ident.basis == "profile" and ident.id not in profiles.profiles and profiles.profiles:
            issues.append({"code": "register-profile-missing", "severity": "warning", "category": "needs-review",
                           "path": "dashboard/config/narrator_identities.toml", "ids": [ident.id],
                           "message": f"{ident.id} ('{ident.name}') is registered with basis 'profile' but no "
                                      "profile file starts with this ID."})
    if cfg.schemes and not anchor:
        issues.append({"code": "anchor-missing", "severity": "warning", "category": "needs-review",
                       "path": "dashboard/config/tabaqat.toml",
                       "message": "No [levels] anchor is configured, so no transmission levels can be computed."})

    # ------------------------------------------------------------------ review queues
    items: list[dict] = []

    def add(queue: str, severity: str, title: str, detail: str = "", **extra) -> None:
        items.append({"queue": queue, "severity": severity, "title": title, "detail": detail,
                      "ids": extra.pop("ids", []), "records": extra.pop("records", []),
                      "routes": extra.pop("routes", []), "path": extra.pop("path", None),
                      "line": extra.pop("line", None), **extra})

    all_issues = list(extra_issues or []) + issues
    for it in all_issues:
        if it.get("blocking"):
            add("blocking", "error", it["message"], f"code: {it['code']}", ids=it.get("ids", []),
                path=it.get("path"), line=it.get("line"), code=it["code"])
    for u in unresolved:
        cands = "; ".join(f"{c['name']} ({c['id']}): {c['reason']}" for c in u["candidates"])
        add("unresolved", "info", f"“{u['form']}” in {u['nid']}",
            u["reason"] + (f". Candidates: {cands}" if cands else ". No candidate in the register."),
            records=[u["nid"]], routes=[u["route"]], ids=[c["id"] for c in u["candidates"]], path=u["path"],
            line=u["line"], pos=u["pos"], form=u["form"], arabic=u["arabic"],
            action="Add the form to a narrator in dashboard/config/narrator_identities.toml (a record-scoped "
                   "alias with its evidence), or add a new [[identity]] if this is a person not yet registered.")
    dup = candidate_duplicates(reg)
    for d in dup:
        if d["state"] == "distinct":
            continue
        add("duplicates", "info", f"{d['names'][0]} ({d['ids'][0]}) and {d['names'][1]} ({d['ids'][1]})",
            (d["note"] or "; ".join(d["reasons"])) + ". Kept as two people until evidence decides.",
            ids=d["ids"], state=d["state"],
            action="If they are one person, keep one ID, move the other ID to former_ids and merge the aliases. "
                   "If they are different people, add a [[distinct]] rule with the evidence.")
    for ident in sorted(reg.identities.values(), key=lambda i: i.id):
        if ident.status != "accepted":
            add("identity", "info", f"{ident.name} ({ident.id}) is {ident.status}",
                ident.evidence or ident.note or "No evidence recorded yet.", ids=[ident.id],
                action="Record the evidence and set status = \"accepted\", or remove the entry.")
        for s in ident.scoped:
            if s.status != "accepted" or s.basis == "editorial":
                label = "proposed" if s.status != "accepted" else "editorial identification"
                add("identity", "info",
                    f"{', '.join('“' + f + '”' for f in s.forms)} → {ident.name} ({ident.id}): {label}",
                    s.evidence or "No evidence recorded.", ids=[ident.id], records=list(s.records),
                    action="Confirm against the record or its parallel routes; then set basis/status accordingly.")
    for mp in reg.mappings:
        if mp.status != "accepted":
            add("identity", "info", f"Mapping {mp.describe()} → {mp.id} is {mp.status}", mp.evidence,
                ids=[mp.id], records=[mp.record])
    for it in all_issues:
        if it["code"] in {"register-no-evidence", "mapping-no-evidence"}:
            add("identity", it["severity"], it["message"], f"code: {it['code']}", ids=it.get("ids", []),
                records=it.get("records", []), code=it["code"],
                action="Write the evidence (the record itself, a parallel route or a biographical source) in "
                       "dashboard/config/narrator_identities.toml; an identification without evidence is not applied.")
    conflict_codes = {"mapping-conflict", "alias-conflict", "scoped-alias-conflict", "assertion-conflict",
                      "duplicate-id", "identity-duplicate-id", "distinct-violation"}
    for it in all_issues:
        if it["code"] in conflict_codes or "conflict" in it["code"]:
            add("conflicts", it["severity"], it["message"], f"code: {it['code']}", ids=it.get("ids", []),
                path=it.get("path"), code=it["code"])
    shown = scheme.id if scheme is not None else None

    def of_scheme(items: list[dict]) -> list[dict]:
        return [x for x in items if x["scheme"] == shown]

    for r in population:
        if r["state"] == "disputed":
            live = [x for x in of_scheme(r["assertions"]) if x["status"] != "rejected"]
            add("conflicts", "warning",
                f"{r['name']} ({r['id']}): disputed ṭabaqa — " + " or ".join(str(x["tabaqa"]) for x in live),
                " ".join(dict.fromkeys(x["note"] for x in live if x["note"])) or
                "; ".join(f"ṭabaqa {x['tabaqa']} «{x['phrase']}» ({x['status']})" for x in live),
                ids=[r["id"]], state="disputed",
                action="Check the reading in a printed edition; then mark one assertion accepted and the other "
                       "rejected in dashboard/config/tabaqat.toml.")
    for r in population:
        if r["state"] == "proposed":
            x = next((x for x in of_scheme(r["assertions"]) if x["status"] == "proposed"), None)
            add("classification", "info", f"{r['name']} ({r['id']}): proposed ṭabaqa {r['tabaqa_proposed']}",
                (x["note"] or x["identification"] or "Awaiting confirmation.") if x else "", ids=[r["id"]],
                state="proposed",
                action="Check the quoted entry against the narrator's teachers and students; then set "
                       "status = \"accepted\" in dashboard/config/tabaqat.toml.")
        elif r["state"] == "awaiting":
            add("classification", "info", f"{r['name']} ({r['id']}): not yet looked up", "", ids=[r["id"]],
                state="awaiting",
                action="Look the narrator up in the scheme's source and add an [[assertion]] (with the quoted "
                       "entry) or a [[lookup]] recording that no entry was found.")
        elif r["state"] in {"no-entry", "no-statement", "ambiguous"}:
            lk = next((x for x in of_scheme(r["lookups"]) if x["result"] == r["state"]), {})
            add("classification", "info", f"{r['name']} ({r['id']}): {STATE_LABELS[r['state']]}",
                lk.get("note", ""), ids=[r["id"]], state=r["state"],
                action="" if r["state"] == "no-entry" else
                "Decide from the narrator's teachers, students and dates; then replace the [[lookup]] by an "
                "[[assertion]] quoting the entry.")
        elif r["state"] == "assigned":
            x = next((x for x in of_scheme(r["assertions"]) if x["status"] == "accepted"), None)
            if x and not x["complete"]:
                add("classification", "info", f"{r['name']} ({r['id']}): the quoted entry is cut short",
                    "The generation statement is quoted, but the end of the entry was not captured.",
                    ids=[r["id"]], state="assigned")
    # Generation order along the recorded transmission edges.  A description of the data, not a
    # judgement: a student of an earlier generation than his teacher, or five or more generations
    # between neighbours, is a reason to re-read the route as recorded.
    tab_of = {r["id"]: r["tabaqa"] for r in narrator_rows if r["tabaqa"] is not None}
    for (student, teacher), e in sorted(edges.items()):
        if student not in tab_of or teacher not in tab_of:
            continue
        diff = tab_of[student] - tab_of[teacher]
        if 0 <= diff < 5:
            continue
        s_name, t_name = reg.identities[student].name, reg.identities[teacher].name
        kind = "earlier" if diff < 0 else "far"
        title = (f"{s_name} (ṭabaqa {tab_of[student]}) transmits from {t_name} (ṭabaqa {tab_of[teacher]})"
                 + (": the student's generation is the earlier one" if diff < 0 else f": {diff} generations apart"))
        detail = "Recorded in " + ", ".join(sorted(e["records"])) + "."
        if e["broken"]:
            detail += (" A supplementary list already marks this link as broken in "
                       + ", ".join(sorted(e["broken"])) + ".")
        add("generations", "info", title, detail, ids=[student, teacher], records=sorted(e["records"]),
            kind=kind, diff=diff,
            action="Re-read the chain in the record and the two classifications. The generations are Ibn Ḥajar's; "
                   "this note is a prompt, not a ruling on the route.")
    for row in route_rows:
        reasons = []
        if not row["anchored"]:
            reasons.append(row["note"])
        causes = sorted({m["why"] for m in row["m"] if m["why"]})
        if row["anchored"] and row["status"] == "partial":
            reasons.append("levels are not exact beyond: " + "; ".join(causes) if causes
                           else "some positions have no exact level")
        if row["repeated"]:
            names = [reg.identities[k].name for k in row["repeated"] if k in reg.identities]
            reasons.append("the same narrator is recorded at more than one position: " + ", ".join(names))
        if row["borrowed"]:
            reasons.append("route reproduced from " + (", ".join(row["borrowed_from"]) or "another record")
                           + " (not independent evidence)")
        if reasons:
            add("routes", "info", f"{row['nid']} — route {row['route']}" + (f" ({'; '.join(row['branch'])})" if row["branch"] else ""),
                "; ".join(reasons), records=[row["nid"]], routes=[row["id"]], path=row["path"], line=row["line"],
                status=row["status"], borrowed=row["borrowed"])
    for ann in annotations.annotations:
        if ann.status in {"unlocated", "unknown-narration"} or ann.issues:
            add("annotations", "warning" if ann.status in {"unlocated", "unknown-narration"} else "info",
                f"{ann.id}: {ann.status}", "; ".join(ann.issues) or ann.locator, records=[ann.narration_id],
                path=ann.path, line=ann.line, annotation=ann.id)
        elif ann.status == "record-level":
            add("annotations", "info", f"{ann.id}: attached to the record, not to an edge",
                "; ".join(t.detail for t in ann.targets if t.detail) or ann.locator, records=[ann.narration_id],
                path=ann.path, line=ann.line, annotation=ann.id)
    for it in all_issues:
        if it["code"] in {"annotation-no-table", "annotation-count-mismatch"}:
            add("annotations", it["severity"], it["message"], f"code: {it['code']}", path=it.get("path"))
    for f in inventory.files:
        if f.status in {"unsupported", "not-read", "not-configured"}:
            add("files", "warning" if f.status == "unsupported" else "info", f.path, f.detail, path=f.path,
                status=f.status, collection=f.collection)
    for it in all_issues:
        if it["code"].startswith("profile-") or it["code"] == "register-profile-missing":
            add("profiles", it["severity"], it["message"], f"code: {it['code']}", ids=it.get("ids", []),
                path=it.get("path"), code=it["code"])
        elif it["code"].startswith("collection-"):
            add("files", it["severity"], it["message"], f"code: {it['code']}", path=it.get("path"))
    for ident in sorted(reg.identities.values(), key=lambda i: i.id):
        if ident.note:
            add("notes", "info", f"{ident.name} ({ident.id})", ident.note, ids=[ident.id])
    for d in dup:
        if d["state"] == "distinct":
            add("notes", "info", f"Kept distinct: {d['names'][0]} ({d['ids'][0]}) / {d['names'][1]} ({d['ids'][1]})",
                d["rule"], ids=d["ids"])

    queue_counts = Counter(i["queue"] for i in items)
    inv_by_collection: dict[str, Counter] = defaultdict(Counter)
    for f in inventory.files:
        inv_by_collection[f.collection or ""][f.status] += 1
    review_out = {
        "schema": TABAQAT_SCHEMA_VERSION,
        "queues": [{"id": q, "label": label, "count": queue_counts.get(q, 0)} for q, label in QUEUE_LABELS.items()],
        "items": items,
        "blocking": [i for i in items if i["queue"] == "blocking"],
        "candidate_duplicates": dup,
        "collections": [{"id": c.id, "path": c.path, "adapter": c.adapter, "label": c.label or c.id,
                         "annotation_type": c.annotation_type, "note": c.note, "configured": c.configured,
                         "files": dict(sorted(inv_by_collection.get(c.id, {}).items()))}
                        for c in inventory.collections],
        "files": [{"path": f.path, "collection": f.collection, "status": f.status, "detail": f.detail}
                  for f in inventory.files],
        "tables": annotations.tables,
    }

    # ------------------------------------------------------------------ headline metrics
    ann_types = Counter(a.type for a in annotations.annotations)
    assigned = state_counts.get("assigned", 0)
    # Three groups that always add up to the identified narrators: a generation is assigned; a
    # decision or a lookup is still owed; or the lookup is done and the source gives no generation.
    awaiting = sum(state_counts.get(s, 0) for s in AWAITING_STATES)
    silent = sum(state_counts.get(s, 0) for s in SOURCE_SILENT_STATES)
    metrics = {
        "narrators": len(population),
        "assigned": assigned,
        "awaiting_classification": awaiting,
        "no_generation_in_source": silent,
        "states": {s: state_counts.get(s, 0) for s in STATE_LABELS},
        "records": len(records),
        "routes": len(route_rows),
        "routes_independent": sum(1 for r in route_rows if r["independent"]),
        "routes_borrowed": sum(1 for r in route_rows if r["borrowed"]),
        "routes_by_status": {s: route_status.get(s, 0) for s in ("exact", "partial", "unanchored")},
        "mentions": dict(sorted(mention_counts.items())),
        "unresolved_mentions": len(unresolved),
        "annotations": dict(sorted(ann_types.items())),
        "annotated_records": len(ann_by_record),
        "profiles": {"total": len(profiles.profiles),
                     "researched": sum(1 for p in profiles.profiles.values() if p.state == "content"),
                     "empty": sum(1 for p in profiles.profiles.values() if p.state != "content")},
        "register": {"identities": len(reg.identities),
                     "accepted": sum(1 for i in reg.identities.values() if i.status == "accepted"),
                     "without_occurrence": sum(1 for r in narrator_rows if not r["occurs"])},
        "max_level": max((lv for r in population for lv in r["levels"]), default=0),
    }
    tabaqat_out = {
        "schema": TABAQAT_SCHEMA_VERSION,
        "scheme": scheme_out,
        "other_schemes": other_schemes,
        "anchor": None if not anchor else {"id": anchor, "name": reg.identities[anchor].name,
                                           "short": anchor_short, "arabic": reg.identities[anchor].arabic},
        "state_groups": {"awaiting": list(AWAITING_STATES), "source_silent": list(SOURCE_SILENT_STATES)},
        "labels": {"states": STATE_LABELS, "research": RESEARCH_LABELS, "levels": STATUS_LABELS,
                   "basis": BASIS_LABELS, "queues": QUEUE_LABELS, "identification": IDENTIFICATION_LABELS,
                   "assertion_status": ASSERTION_STATUS_LABELS, "assertion_basis": ASSERTION_BASIS_LABELS,
                   "lookup_results": LOOKUP_RESULT_LABELS},
        "metrics": metrics,
        "narrators": narrator_rows,
        "routes": route_rows,
        "records": record_rows,
        "sources": source_rows,
        "annotations": [a.to_dict(canon.route_keys) for a in annotations.annotations],
        "annotation_types": {k: {kk: vv for kk, vv in sorted(v.items())} for k, v in sorted(annotations.types.items())
                             if ann_types.get(k) or v.get("collections")},
        "unresolved": unresolved,
    }
    profiles_out = {"schema": TABAQAT_SCHEMA_VERSION,
                    "profiles": {nid: p.to_dict() for nid, p in sorted(profiles.profiles.items())}}
    counts = {"tabaqat_narrators": metrics["narrators"], "tabaqat_assigned": assigned,
              "tabaqat_unresolved_mentions": len(unresolved), "tabaqat_annotations": len(annotations.annotations),
              "tabaqat_profiles": len(profiles.profiles), "tabaqat_review_items": len(items)}
    return TabaqatResult({"tabaqat.json": tabaqat_out, "tabaqat_profiles.json": profiles_out,
                          "tabaqat_review.json": review_out}, issues, counts)
