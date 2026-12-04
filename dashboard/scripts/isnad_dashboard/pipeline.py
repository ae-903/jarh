"""End-to-end generation of all dashboard datasets."""

from __future__ import annotations

import datetime as _dt
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

from . import METHODOLOGY_VERSION, SCHEMA_VERSION
from .analysis import RELATION_LABELS, STANDARDS, Analysis, build_occurrences
from .annotations import load_annotations
from .canonical import resolve_canonical
from .discovery import discover, resolve_sources
from .history import commit_info, growth, repository_slug
from .identity import resolve_identities
from .inventory import build_inventory, load_collections
from .metrics import METRIC_DEFINITIONS
from .profiles import load_profiles
from .register import legacy_register, load_canonical_register
from .schemes import load_tabaqat_config
from .tabaqat import build_tabaqat
from .text import content_tokens, name_specificity

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


CONFIG_FILES = {"register": "narrator_identities.toml", "sources": "sources.toml",
                "collections": "collections.toml", "tabaqat": "tabaqat.toml"}


def load_all_config(config_dir: Path | None) -> tuple[dict[str, dict], list[dict]]:
    """Read the dashboards' own configuration (never research data).

    A configuration file that cannot be parsed blocks publication: building
    without the register or the classification file would silently change who
    is counted as whom.
    """
    issues: list[dict] = []
    data: dict[str, dict] = {key: {} for key in CONFIG_FILES}
    if config_dir is None:
        return data, issues
    for key, name in CONFIG_FILES.items():
        path = config_dir / name
        if not path.exists():
            continue
        try:
            data[key] = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            issues.append({"code": "config-invalid", "severity": "error", "category": "data-error", "blocking": True,
                           "path": f"dashboard/config/{name}", "message": f"Configuration file could not be read: {exc}"})
    return data, issues


def load_config(config_dir: Path | None) -> tuple[dict, dict, list[dict]]:
    """Register and source configuration (kept for callers of the original API)."""
    data, issues = load_all_config(config_dir)
    return data["register"], data["sources"], issues


def _source_compiler_by_path(records, record_source, sources) -> dict[str, str | None]:
    return {r.path: sources[record_source[r.path]].compiler for r in records}


def _fill_boundaries_from_source(records, record_source, sources) -> None:
    """Fallback compiler boundary: first element equals the source's documented compiler."""
    for rec in records:
        compiler = sources[record_source[rec.path]].compiler
        if not compiler:
            continue
        comp_tokens = set(content_tokens(compiler))
        for route in rec.routes:
            if route.boundary is not None or not route.mentions:
                continue
            first = route.mentions[0].element
            if first.kind == "narrator" and content_tokens(first.name) and set(content_tokens(first.name)) <= comp_tokens:
                route.boundary = 1
                route.boundary_basis = "first flow element matches the compiler documented for this source"
                route.mentions[0].role = "compiler-side"


def generate(narrations_dir: Path, repo_root: Path, config_dir: Path | None = None,
             commit: dict | None = None, slug: str | None = None, branch: str | None = None,
             generated_at: str | None = None, include_history: bool = True) -> dict:
    """Return ``{filename: json-serialisable object}`` for every dataset."""
    config, config_issues = load_all_config(config_dir)
    register_data, sources_config = config["register"], config["sources"]
    found = discover(narrations_dir, repo_root)
    # A narration ID used by several files: keep occurrence identifiers unique
    # (the first file in path order is the counted one; see build_occurrences).
    id_uses = Counter()
    for rec in found.records:
        id_uses[rec.narration_id] += 1
        if id_uses[rec.narration_id] > 1:
            for route in rec.routes:
                route.occurrence_id = f"{route.occurrence_id}~file{id_uses[rec.narration_id]}"
    sources, record_source, source_issues = resolve_sources(found.records, found.folders, sources_config)
    _fill_boundaries_from_source(found.records, record_source, sources)
    # One register for both dashboards: the canonical register decides which
    # mentions denote the same person; name-based matching only handles the rest.
    creg = load_canonical_register(register_data)
    register = legacy_register(creg)
    compilers = _source_compiler_by_path(found.records, record_source, sources)
    canon = resolve_canonical(found.records, creg, compilers)
    ir = resolve_identities(found.records, register, compilers, canonical=canon, creg=creg)
    occs, occ_issues = build_occurrences(found.records, record_source, ir)

    # Other collections: narrator profiles, supplementary lists, reference files.
    specs, collection_issues = load_collections(config["collections"], repo_root, narrations_dir)
    profile_set = load_profiles(repo_root, [s for s in specs if s.adapter == "profiles"])
    annotation_set = load_annotations(repo_root, [s for s in specs if s.adapter == "annotation-table"],
                                      found.records, creg, canon, compilers,
                                      (config["collections"] or {}).get("annotation_type"))
    read_status: dict[str, tuple[str, str]] = {}
    for rec in found.records:
        read_status[rec.path] = ("read", f"narration record, {len(rec.routes)} recorded route{'' if len(rec.routes) == 1 else 's'}")
    for skipped in found.skipped:
        read_status[skipped["path"]] = ("not-read", skipped["reason"])
    for meta in found.folders.values():
        read_status[meta.path] = ("documentation", "source description (README)")
    read_status.update(profile_set.read_status)
    read_status.update(annotation_set.read_status)
    inventory = build_inventory(repo_root, specs, read_status)
    tabaqat_config = load_tabaqat_config(config["tabaqat"], creg)

    analyses = {std: Analysis(occs, ir, std) for std in STANDARDS}
    chains = {std: {"complete": analyses[std].chains("complete"), "core": analyses[std].chains("core")}
              for std in STANDARDS}
    summaries = {std: analyses[std].summary(chains[std]["complete"], chains[std]["core"], found.records)
                 for std in STANDARDS}
    overlaps = {std: analyses[std].overlaps(chains[std]["complete"], chains[std]["core"]) for std in STANDARDS}
    source_members = defaultdict(list)
    for rec in found.records:
        source_members[record_source[rec.path]].append(rec.narration_id)
    source_meta = {sid: {"records": source_members[sid]} for sid in sources}
    source_stats = {std: analyses[std].sources(chains[std]["complete"], chains[std]["core"], source_meta)
                    for std in STANDARDS}
    narrator_stats = {std: analyses[std].narrators(chains[std]["complete"]) for std in STANDARDS}

    commit = commit if commit is not None else commit_info(repo_root)
    slug = slug if slug is not None else repository_slug(repo_root)
    repo_url = f"https://github.com/{slug}" if slug else None
    ref = commit.get("sha") or branch or "HEAD"
    generated_at = generated_at or _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    # ------------------------------------------------------------------ occurrences
    occ_rows = []
    for o in occs:
        route, rec = o.route, o.record
        row = {
            "id": route.occurrence_id, "narration_id": rec.narration_id, "path": rec.path,
            "folder": rec.folder, "source": o.source_id, "route": route.route_no, "label": route.label,
            "branch": route.branch, "flags": sorted(route.flags), "notes": route.notes,
            "counted": o.counted, "excluded_reason": o.excluded_reason, "borrowed_from": route.borrowed_from,
            "english": route.english_line, "arabic": route.arabic_line, "line": route.line_no,
            "boundary": route.boundary, "boundary_basis": route.boundary_basis, "links": o.links,
            "m": [{
                "n": m.element.name, "k": m.element.kind, "x": m.element.expanded, "al": m.element.aliases,
                "no": m.element.notes, "ci": m.element.citation, "ar": m.arabic, "ln": m.listed_name,
                "la": m.listed_arabic, "le": m.list_evidence, "r": m.role,
                "c": o.cids[i], "p": o.pids[i],
            } for i, m in enumerate(route.mentions)],
        }
        for std in STANDARDS:
            info = analyses[std].info[route.occurrence_id]
            row[std[0]] = {
                "chain": info["chain_id"], "core": info["core_id"], "classified": info["classified"],
                "incomplete": info["incomplete"], "unresolved_reference": info["unresolved_reference"],
                "abbreviated": info["abbreviated"], "length": info["length"], "core_length": info["core_length"],
                "unresolved_positions": info["unresolved_identity_positions"],
            }
        occ_rows.append(row)

    # ------------------------------------------------------------------ chains
    conf_complete = chains["confirmed"]["complete"]
    prov_complete = chains["provisional"]["complete"]
    occ_index = {o.route.occurrence_id: o for o in occs}
    prov_of_conf = {}
    conf_of_prov = defaultdict(set)
    core_of_chain = defaultdict(set)
    for std in STANDARDS:
        for o in analyses[std].counted:
            info = analyses[std].info[o.route.occurrence_id]
            if info["core_id"]:
                core_of_chain[(std, info["chain_id"])].add(info["core_id"])
    for o in analyses["confirmed"].counted:
        c = analyses["confirmed"].info[o.route.occurrence_id]["chain_id"]
        p = analyses["provisional"].info[o.route.occurrence_id]["chain_id"]
        prov_of_conf[c] = p
        conf_of_prov[p].add(c)

    def chain_rows(std: str, level: str) -> list[dict]:
        rows = []
        variants = defaultdict(set)
        if level == "core":
            for o in analyses[std].counted:
                info = analyses[std].info[o.route.occurrence_id]
                if info["core_id"]:
                    variants[info["core_id"]].add(info["chain_id"])
        for c in sorted(chains[std][level].values(), key=lambda x: (-x["occurrence_count"], x["id"])):
            row = {
                "id": c["id"], "seq": c["sequence"], "links": c["links"], "length": c["length"],
                "occ": c["occurrences"], "narrations": sorted(c["narrations"]),
                "sources": dict(sorted(c["sources"].items())), "folders": sorted(c["folders"]),
                "n_occ": c["occurrence_count"], "n_src": c["source_count"], "n_nar": c["narration_count"],
                "cross_source": c["cross_source"], "exclusive_source": c["exclusive_source"],
                "repeated_within_source": c["repeated_within_source"], "duplicate_class": c["duplicate_class"],
                "completeness": c["completeness"], "classified": c["classified"], "example": c["example"],
            }
            if level == "complete":
                cores = sorted(core_of_chain.get((std, c["id"]), []))
                row["core"] = cores[0] if len(cores) == 1 else None
                if std == "confirmed":
                    row["provisional"] = prov_of_conf.get(c["id"])
                    row["potential_duplicates"] = sorted(conf_of_prov.get(prov_of_conf.get(c["id"]), set()) - {c["id"]})
                else:
                    row["confirmed_members"] = sorted(conf_of_prov.get(c["id"], set()))
            else:
                row["complete_variants"] = sorted(variants.get(c["id"], set()))
            rows.append(row)
        return rows

    chains_out = {std: {lvl: chain_rows(std, lvl) for lvl in ("complete", "core")} for std in STANDARDS}

    # ------------------------------------------------------------------ narrators
    member_pid = {}
    for pid, g in ir.provisional_groups.items():
        for m in g["members"]:
            member_pid[m] = pid

    def stats_row(st: dict | None) -> dict:
        if not st:
            return {"appearances": 0, "chains": 0, "narrations": 0, "sources": 0, "teachers": [], "students": [],
                    "citations": [], "chain_ids": [], "narration_ids": [], "source_ids": [], "compiler_side": 0}
        return {
            "appearances": st["appearances"], "chains": len(st["chains"]), "narrations": len(st["narrations"]),
            "sources": len(st["sources"]),
            "teachers": sorted(([k, v] for k, v in st["teachers"].items()), key=lambda x: (-x[1], x[0])),
            "students": sorted(([k, v] for k, v in st["students"].items()), key=lambda x: (-x[1], x[0])),
            "citations": sorted(([k, v] for k, v in st["citation_links"].items()), key=lambda x: (-x[1], x[0])),
            "chain_ids": sorted(st["chains"]), "narration_ids": sorted(st["narrations"]),
            "source_ids": sorted(st["sources"]), "compiler_side": st["positions"].get("compiler-side", 0),
        }

    ident_rows = []
    for ident in sorted(ir.identities.values(), key=lambda i: i.id):
        if ident.kind == "gap":
            continue
        row = {
            "id": ident.id, "kind": ident.kind, "display": ident.display,
            "full_name": max(ident.forms or [ident.display], key=lambda f: (len(content_tokens(f)), len(f), f)),
            "arabic": ident.best_arabic(), "arabic_forms": [a for a, _ in ident.arabic.most_common()],
            "forms": [{"form": f, "count": c} for f, c in sorted(ident.forms.items(), key=lambda x: (-x[1], x[0]))],
            "status": ident.status, "evidence": ident.evidence, "register_id": ident.register_id,
            "narration_id": ident.narration_id, "specificity": ident.specificity or name_specificity(ident.display),
            "provisional": member_pid.get(ident.id), "stats": stats_row(narrator_stats["confirmed"].get(ident.id)),
        }
        ident_rows.append(row)
    group_rows = []
    for pid, g in sorted(ir.provisional_groups.items()):
        members = g["members"]
        arabic = Counter()
        for m in members:
            arabic.update(ir.identities[m].arabic)
        group_rows.append({
            "id": pid, "display": g["display"], "anchor": g["anchor"], "members": members,
            "provisional": g["provisional"], "arabic": arabic.most_common(1)[0][0] if arabic else None,
            "links": g["links"], "stats": stats_row(narrator_stats["provisional"].get(pid)),
        })
    narrators_out = {
        "identities": ident_rows,
        "provisional_groups": group_rows,
        "potential_links": ir.potential_links,
        "ambiguous": ir.ambiguous,
    }

    # ------------------------------------------------------------------ sources
    source_rows = []
    for sid, src in sorted(sources.items()):
        source_rows.append({
            "source_id": sid, "title": src.title, "arabic_title": src.arabic_title, "compiler": src.compiler,
            "prefixes": src.prefixes, "folders": src.folders, "readme": src.readme,
            "title_variants": src.title_variants, "basis": src.basis,
            "records": sorted(source_members[sid]),
            "stats": {std: {k: v for k, v in source_stats[std]["per_source"].get(sid, {}).items()}
                      for std in STANDARDS},
        })
    titles = Counter(s["title"] for s in source_rows)
    for s in source_rows:
        s["display_title"] = s["title"] if titles[s["title"]] == 1 or not s["compiler"] else f"{s['title']} ({s['compiler']})"
    sources_out = {"sources": source_rows,
                   "overlap": {std: source_stats[std]["overlap"] for std in STANDARDS},
                   "empty_folders": sorted(f for f, meta in found.folders.items()
                                           if not any(r.folder == f for r in found.records)
                                           and not any(r.folder.startswith(f + "/") for r in found.records))}

    # ------------------------------------------------------------------ audit
    def group_evidence(chain: dict, std: str) -> dict:
        positions = []
        for pos, ident_id in enumerate(chain["seq"]):
            forms = {}
            for occ_id in chain["occ"]:
                o = occ_index[occ_id]
                ids = o.cids if std == "confirmed" else o.pids
                if pos < len(o.route.mentions):
                    forms[occ_id] = o.route.mentions[pos].element.name
            ident = ir.identities.get(ident_id)
            positions.append({
                "identity": ident_id, "display": ident.display if ident else ident_id,
                "status": ident.status if ident else ("provisional group" if ident_id.startswith("P") else ""),
                "forms": forms, "distinct_forms": sorted(set(forms.values())),
            })
        return {"chain": chain["id"], "occurrences": chain["occ"], "sources": chain["sources"],
                "positions": positions}

    duplicate_groups = [group_evidence(c, "confirmed") for c in chains_out["confirmed"]["complete"] if c["n_occ"] > 1]
    potential = []
    for p in chains_out["provisional"]["complete"]:
        members = p["confirmed_members"]
        if len(members) < 2:
            continue
        conf_rows = {c["id"]: c for c in chains_out["confirmed"]["complete"] if c["id"] in members}
        diffs = []
        seqs = [conf_rows[m]["seq"] for m in members if m in conf_rows]
        for pos in range(min(len(s) for s in seqs) if seqs else 0):
            ids_here = sorted({s[pos] for s in seqs})
            if len(ids_here) > 1:
                diffs.append({"position": pos, "identities": ids_here,
                              "displays": [ir.identities[i].display if i in ir.identities else i for i in ids_here],
                              "provisional": p["seq"][pos]})
        potential.append({"provisional_chain": p["id"], "confirmed_chains": members, "n_occ": p["n_occ"],
                          "sources": p["sources"], "differences": diffs,
                          "incomplete": p["completeness"] == "incomplete"})
    core_groups = []
    for c in chains_out["confirmed"]["core"]:
        if len(c["complete_variants"]) > 1:
            core_groups.append({"core": c["id"], "complete_chains": c["complete_variants"], "n_occ": c["n_occ"],
                                "sources": c["sources"], "classified": c["classified"]})
    excluded = [{"occurrence": o.route.occurrence_id, "narration_id": o.record.narration_id, "path": o.record.path,
                 "reason": o.excluded_reason} for o in occs if not o.counted]
    # Identity review queue: unresolved name forms ranked by the occurrences they affect.
    review: dict[str, dict] = {}
    link_by_member = {}
    for pl in ir.potential_links:
        link_by_member.setdefault(pl["a"], pl)
    amb_by_id = {a["id"]: a for a in ir.ambiguous}
    for o in analyses["confirmed"].counted:
        for pos in analyses["confirmed"].info[o.route.occurrence_id]["unresolved_identity_positions"]:
            m = o.route.mentions[pos]
            ident = ir.identities[o.cids[pos]]
            key = m.element.name
            entry = review.setdefault(key, {"form": key, "occurrences": 0, "records": set(), "identities": set(),
                                            "suggested": Counter(), "ambiguous": 0, "unmatched": 0,
                                            "arabic": Counter(), "classification_gain": 0})
            entry["occurrences"] += 1
            entry["records"].add(o.record.narration_id)
            entry["identities"].add(ident.id)
            if m.arabic:
                entry["arabic"][m.arabic] += 1
            pid = o.pids[pos]
            group = ir.provisional_groups.get(pid)
            amb = amb_by_id.get(ident.id)
            if amb and amb["candidate_count"] > 1:
                entry["ambiguous"] += 1
            elif amb and amb["candidate_count"] == 0:
                entry["unmatched"] += 1
            elif group:
                anchor = ir.identities.get(group["anchor"])
                if anchor and anchor.kind == "shared":
                    entry["suggested"][anchor.id] += 1
            info = analyses["confirmed"].info[o.route.occurrence_id]
            if (not info["incomplete"] and not info["unresolved_reference"]
                    and len(info["unresolved_identity_positions"]) == 1):
                entry["classification_gain"] += 1
    review_rows = []
    for entry in review.values():
        suggestion = entry["suggested"].most_common(1)[0][0] if entry["suggested"] else None
        sugg_ident = ir.identities.get(suggestion) if suggestion else None
        review_rows.append({
            "form": entry["form"], "occurrences": entry["occurrences"], "records": sorted(entry["records"]),
            "identities": sorted(entry["identities"]), "arabic": entry["arabic"].most_common(1)[0][0] if entry["arabic"] else None,
            "suggested_identity": suggestion, "suggested_display": sugg_ident.display if sugg_ident else None,
            "suggested_full_name": max(sugg_ident.forms, key=lambda f: (len(content_tokens(f)), len(f), f)) if sugg_ident and sugg_ident.forms else None,
            "ambiguous_mentions": entry["ambiguous"], "unmatched_mentions": entry["unmatched"],
            "classification_gain": entry["classification_gain"],
        })
    review_rows.sort(key=lambda r: (-r["occurrences"], r["form"]))
    audit_out = {
        "relation_labels": RELATION_LABELS,
        "overlaps": overlaps,
        "duplicate_groups": duplicate_groups,
        "potential_duplicates": potential,
        "core_groups": core_groups,
        "excluded_occurrences": excluded,
        "identity_review": review_rows,
    }

    # ------------------------------------------------------------------ quality
    issues: list[dict] = []
    for item in config_issues + found.issues:
        issues.append({"category": "data-error", **item})
    # Integrity of the register, the classifications and the collection list:
    # an error here would change who is counted as whom, so it blocks publication.
    for item in creg.issues + canon.issues + tabaqat_config.issues + collection_issues:
        issues.append({"category": "needs-review" if item["severity"] == "info" else "data-error",
                       "blocking": item["severity"] == "error", **item})
    for item in profile_set.issues + annotation_set.issues + inventory.issues:
        issues.append({"category": "needs-review", "blocking": item.get("code") == "profile-duplicate-id", **item})
    tabaqat = build_tabaqat(found.records, occs, record_source, sources, creg, canon, tabaqat_config,
                            profile_set, annotation_set, inventory, extra_issues=issues)
    for item in tabaqat.issues:
        issues.append({"category": "needs-review", **item})
    for item in source_issues:
        cat = "needs-review" if item["severity"] == "warning" else "scholarly-feature"
        issues.append({"category": cat, **item})
    for item in occ_issues:
        issues.append(item)
    for rec in found.records:
        for item in rec.issues:
            category = {"no-isnad-data": "scholarly-feature", "missing-extension": "data-error",
                        "arabic-english-flow-mismatch": "needs-review", "chain-list-unaligned": "needs-review",
                        "unbalanced-brackets": "data-error", "missing-flow-section": "data-error",
                        "missing-narration-id": "data-error", "id-filename-mismatch": "data-error",
                        "unrecognised-id-format": "needs-review", "arabic-only-flow": "needs-review",
                        "flow-label-script-mismatch": "needs-review"}.get(item["code"], "needs-review")
            issues.append({"category": category, "path": rec.path, "narration_id": rec.narration_id, **item})
    for skipped in found.skipped:
        issues.append({"code": "file-not-parsed", "severity": "warning", "category": "data-error",
                       "path": skipped["path"], "message": f"Not parsed as a narration: {skipped['reason']}."})
    for o in occs:
        route, rec = o.route, o.record
        base = {"path": rec.path, "narration_id": rec.narration_id, "occurrence": route.occurrence_id, "line": route.line_no}
        if route.boundary is None and o.counted:
            issues.append({**base, "code": "core-boundary-undetermined", "severity": "info", "category": "needs-review",
                           "message": f"Route {route.route_no}: the compiler-side boundary is not documented, so no core route is assigned."})
        if "multi-junction" in route.flags:
            issues.append({**base, "code": "multi-junction-expansion", "severity": "info", "category": "needs-review",
                           "message": f"Route {route.route_no}: the flow line has several coupled-narrator junctions; every expanded combination is counted."})
        if "reconstructed" in route.flags:
            issues.append({**base, "code": "reconstructed-route", "severity": "info", "category": "scholarly-feature",
                           "message": f"Route {route.route_no} is an editorial reconstruction from preceding transmission context (as stated in the file)."})
        if route.flags & {"gap", "contextual", "not-reproduced"}:
            issues.append({**base, "code": "incomplete-chain", "severity": "info", "category": "scholarly-feature",
                           "message": f"Route {route.route_no} records omitted or unnamed links ({', '.join(sorted(route.flags & {'gap', 'contextual', 'not-reproduced'}))})."})
        if route.flags & {"anonymous-narrator", "descriptor"}:
            issues.append({**base, "code": "unresolved-reference", "severity": "info", "category": "scholarly-feature",
                           "message": f"Route {route.route_no} contains an unnamed narrator or descriptive reference."})
        if not o.counted:
            issues.append({**base, "code": "occurrence-not-counted", "severity": "info", "category": "scholarly-feature",
                           "message": f"Route {route.route_no} is not counted separately: {o.excluded_reason}."})
    for amb in ir.ambiguous:
        if amb["candidate_count"] > 1:
            ident = ir.identities[amb["id"]]
            issues.append({"code": "ambiguous-identity", "severity": "info", "category": "needs-review",
                           "narration_id": amb["record"],
                           "message": f"'{ident.display}' in {amb['record']} matches {amb['candidate_count']} identified narrators; not merged."})
    for item in issues:
        item.setdefault("path", None)
        item.setdefault("narration_id", None)
        item.setdefault("line", None)
        item.setdefault("blocking", False)
    issues.sort(key=lambda i: (SEVERITY_ORDER.get(i["severity"], 9), i["code"], i.get("path") or "", i.get("line") or 0))
    record_paths = {rec.path for rec in found.records}
    records_with_issues = {i["path"] for i in issues if i.get("path") in record_paths
                           and i["severity"] in {"error", "warning"}}
    quality_out = {
        "issues": issues,
        "blocking": [i for i in issues if i["blocking"]],
        "counts": {"by_severity": dict(Counter(i["severity"] for i in issues)),
                   "by_category": dict(Counter(i["category"] for i in issues)),
                   "by_code": dict(sorted(Counter(i["code"] for i in issues).items()))},
        "records_with_issues": len(records_with_issues),
        "records_with_any_issue": len({i["path"] for i in issues if i.get("path") in record_paths}),
        "skipped_files": found.skipped,
        "commentary_chain_lines": sum(r.commentary_chain_lines for r in found.records),
    }

    # ------------------------------------------------------------------ chart datasets
    def chart_data(std: str) -> dict:
        an = analyses[std]
        complete = chains[std]["complete"]
        infos = [(o, an.info[o.route.occurrence_id]) for o in an.counted]
        length_dist = Counter(i["length"] for _, i in infos)
        rep_dist = Counter(c["occurrence_count"] for c in complete.values())
        src_dist = Counter(c["source_count"] for c in complete.values())
        per_narration = Counter(o.record.narration_id for o in an.counted)
        uniq_per_narration = defaultdict(set)
        for o, i in infos:
            uniq_per_narration[o.record.narration_id].add(i["chain_id"])
        node_counts = Counter()
        node_chains = defaultdict(set)
        edge_counts = Counter()
        edge_chains = defaultdict(set)
        for o, i in infos:
            ids = an.ids(o)
            for idx, (ident, m) in enumerate(zip(ids, o.route.mentions)):
                if m.element.kind in {"narrator", "anonymous"}:
                    node_counts[ident] += 1
                    node_chains[ident].add(i["chain_id"])
                if idx + 1 < len(ids) and o.links[idx] == ">" and m.element.kind in {"narrator", "anonymous"} \
                        and o.route.mentions[idx + 1].element.kind in {"narrator", "anonymous"}:
                    edge_counts[(ident, ids[idx + 1])] += 1
                    edge_chains[(ident, ids[idx + 1])].add(i["chain_id"])
        folders = defaultdict(lambda: {"narrations": set(), "occurrences": 0, "chains": set()})
        for rec in found.records:
            folders[rec.folder or "."]["narrations"].add(rec.narration_id)
        for o, i in infos:
            f = folders[o.record.folder or "."]
            f["occurrences"] += 1
            f["chains"].add(i["chain_id"])
        return {
            "length_distribution": [{"length": k, "occurrences": v} for k, v in sorted(length_dist.items())],
            "repetition_distribution": [{"occurrences": k, "chains": v} for k, v in sorted(rep_dist.items())],
            "sources_per_chain": [{"sources": k, "chains": v} for k, v in sorted(src_dist.items())],
            "occurrences_per_narration": [{"n": k, "narrations": v} for k, v in sorted(Counter(per_narration.values()).items())],
            "unique_per_narration": [{"n": k, "narrations": v} for k, v in sorted(Counter(len(s) for s in uniq_per_narration.values()).items())],
            "top_narrators": [[k, v, len(node_chains[k])] for k, v in sorted(node_counts.items(), key=lambda x: (-x[1], x[0]))[:40]],
            "top_edges": [[a, b, v, len(edge_chains[(a, b)])] for (a, b), v in sorted(edge_counts.items(), key=lambda x: (-x[1], x[0]))[:40]],
            "top_chains": [c["id"] for c in sorted(complete.values(), key=lambda c: (-c["occurrence_count"], -c["source_count"], c["id"]))[:30]],
            "per_folder": [{"folder": f, "narrations": len(v["narrations"]), "occurrences": v["occurrences"],
                            "unique": len(v["chains"])} for f, v in sorted(folders.items())],
            "classification": {
                "classified": summaries[std]["occurrences_classified"],
                "incomplete": summaries[std]["occurrences_incomplete"],
                "unresolved_reference": summaries[std]["occurrences_unresolved_reference"],
                "identity_unresolved": summaries[std]["occurrences_identity_unresolved"],
            },
        }

    stats_out = {std: chart_data(std) for std in STANDARDS}
    stats_out["growth"] = growth(repo_root) if include_history else {"available": False, "reason": "disabled", "points": []}

    summary_out = {
        "confirmed": summaries["confirmed"],
        "provisional": summaries["provisional"],
        "definitions": METRIC_DEFINITIONS,
        "identity": {
            "shared_identities": sum(1 for i in ir.identities.values() if i.kind == "shared"),
            "established_alias_identities": sum(1 for i in ir.identities.values() if i.kind == "shared" and len(i.keys) > 1),
            "record_scoped_references": sum(1 for i in ir.identities.values() if i.kind == "scoped"),
            "anonymous_references": sum(1 for i in ir.identities.values() if i.kind == "anonymous"),
            "descriptor_references": sum(1 for i in ir.identities.values() if i.kind == "descriptor"),
            "gap_placeholders": sum(1 for i in ir.identities.values() if i.kind == "gap"),
            "provisional_groups": len(ir.provisional_groups),
            "provisional_merged_groups": sum(1 for g in ir.provisional_groups.values() if g["provisional"]),
            "potential_links": len(ir.potential_links),
            "ambiguous_multiple": sum(1 for a in ir.ambiguous if a["candidate_count"] > 1),
            "unmatched_short_forms": sum(1 for a in ir.ambiguous if a["candidate_count"] == 0),
            "register_entries": len(creg.identities),
            "register_accepted": sum(1 for i in creg.identities.values() if i.status == "accepted"),
            "register_resolved_mentions": sum(1 for r in canon.resolutions.values() if r.id),
            "register_unresolved_mentions": sum(1 for r in canon.resolutions.values()
                                                if r.kind == "narrator" and not r.id),
        },
        "quality": {"issues": len(issues), "errors": sum(1 for i in issues if i["severity"] == "error"),
                    "warnings": sum(1 for i in issues if i["severity"] == "warning"),
                    "records_with_issues": len(records_with_issues)},
    }

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "methodology_version": METHODOLOGY_VERSION,
        "generated_at": generated_at,
        "commit": {**commit, "url": f"{repo_url}/commit/{commit['sha']}" if repo_url and commit.get("sha") else None},
        "repository": {"slug": slug, "url": repo_url, "branch": branch,
                       "blob_base": f"{repo_url}/blob/{ref}/" if repo_url else None,
                       "tree_base": f"{repo_url}/tree/{ref}/" if repo_url else None},
        "counts": {
            "files_discovered": found.files_discovered,
            "readme_files": len(found.folders),
            "narration_files": len(found.records) + len(found.skipped),
            "records_parsed": len(found.records),
            "files_not_parsed": len(found.skipped),
            "occurrences_recorded": len(occs),
            "occurrences_counted": summaries["confirmed"]["occurrences"],
            "occurrences_classified": summaries["confirmed"]["occurrences_classified"],
            "occurrences_unresolved": summaries["confirmed"]["occurrences_unresolved"],
            "sources": len(sources),
            "issues": len(issues),
            **tabaqat.manifest_counts,
        },
    }
    narration_rows = []
    occ_by_record = defaultdict(list)
    for o in occs:
        occ_by_record[o.record.path].append(o.route.occurrence_id)
    issue_count = Counter(i["path"] for i in issues if i.get("path") in record_paths)
    for rec in found.records:
        narration_rows.append({
            "id": rec.narration_id, "path": rec.path, "folder": rec.folder, "title": rec.title,
            "source": record_source[rec.path], "fields": rec.fields, "flow_notes": rec.flow_notes,
            "has_matn": rec.has_matn, "occurrences": occ_by_record.get(rec.path, []),
            "issues": issue_count.get(rec.path, 0), "commentary_chain_lines": rec.commentary_chain_lines,
            "chain_lists": [{"route": cl.route_key, "label": cl.label,
                             "entries": [{"n": e.number, "en": e.english, "ar": e.arabic, "notes": e.notes,
                                          "compiler": e.is_compiler} for e in cl.entries]}
                            for cl in rec.chain_lists],
        })
    return {
        "narrations.json": {"narrations": narration_rows},
        "manifest.json": manifest,
        "summary.json": summary_out,
        "occurrences.json": {"occurrences": occ_rows},
        "chains.json": chains_out,
        "narrators.json": narrators_out,
        "sources.json": sources_out,
        "audit.json": audit_out,
        "quality.json": quality_out,
        "stats.json": stats_out,
        **tabaqat.datasets,
    }
