"""Deterministic JSON output and internal-consistency validation."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from .analysis import STANDARDS


class ValidationError(Exception):
    pass


def tolerant_console() -> None:
    """Let a console that cannot show a character print an escape for it instead of failing.

    The reports of the command-line tools contain transliterated and Arabic names.  A console or
    a redirected stream with a narrower encoding (an ASCII locale, a legacy Windows code page)
    would otherwise stop the tool with an encoding error, after the data had been written.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate(datasets: dict) -> list[str]:
    """Return a list of internal inconsistencies (empty when everything agrees)."""
    errors: list[str] = []
    occs = datasets["occurrences.json"]["occurrences"]
    occ_ids = {o["id"] for o in occs}
    if len(occ_ids) != len(occs):
        errors.append("duplicate occurrence identifiers")
    idents = {i["id"] for i in datasets["narrators.json"]["identities"]}
    groups = {g["id"] for g in datasets["narrators.json"]["provisional_groups"]}
    sources = {s["source_id"] for s in datasets["sources.json"]["sources"]}
    summary = datasets["summary.json"]
    counted = [o for o in occs if o["counted"]]
    narration_ids = {n["id"] for n in datasets["narrations.json"]["narrations"]}
    for o in occs:
        if o["narration_id"] not in narration_ids:
            errors.append(f"{o['id']}: unknown narration {o['narration_id']}")
        if not o["path"].startswith("narrations/"):
            errors.append(f"{o['id']}: path outside narrations/")
        if o["source"] not in sources:
            errors.append(f"{o['id']}: unknown source {o['source']}")
        for m in o["m"]:
            if m["k"] != "gap" and m["c"] not in idents:
                errors.append(f"{o['id']}: unknown identity {m['c']}")
            if m["k"] == "narrator" and m["p"] not in groups:
                errors.append(f"{o['id']}: unknown provisional group {m['p']}")
    for std in STANDARDS:
        key = std[0]
        complete = {c["id"]: c for c in datasets["chains.json"][std]["complete"]}
        core = {c["id"]: c for c in datasets["chains.json"][std]["core"]}
        s = summary[std]
        if s["occurrences"] != len(counted):
            errors.append(f"{std}: occurrence total mismatch")
        if s["unique_complete"] != len(complete):
            errors.append(f"{std}: unique complete count mismatch")
        if s["unique_core"] != len(core):
            errors.append(f"{std}: unique core count mismatch")
        if sum(c["n_occ"] for c in complete.values()) != len(counted):
            errors.append(f"{std}: chain occurrence counts do not sum to the occurrence total")
        if s["occurrences_classified"] + s["occurrences_unresolved"] != s["occurrences"]:
            errors.append(f"{std}: classified + unresolved != total")
        if s["duplicate_occurrences"] != s["occurrences_classified"] - s["unique_complete_classified"]:
            errors.append(f"{std}: duplicate occurrence formula violated")
        if s["distinct_once"] + s["distinct_repeated"] != s["unique_complete"]:
            errors.append(f"{std}: once + repeated != unique")
        if s["cross_source_chains"] + s["source_exclusive_chains"] != s["unique_complete"]:
            errors.append(f"{std}: cross-source + exclusive != unique")
        for o in counted:
            info = o[key]
            if info["chain"] not in complete:
                errors.append(f"{std}: {o['id']} chain {info['chain']} missing")
            elif o["id"] not in complete[info["chain"]]["occ"]:
                errors.append(f"{std}: {o['id']} not listed in its chain")
            if info["core"] and info["core"] not in core:
                errors.append(f"{std}: {o['id']} core {info['core']} missing")
        for c in complete.values():
            for occ_id in c["occ"]:
                if occ_id not in occ_ids:
                    errors.append(f"{std}: chain {c['id']} references unknown occurrence {occ_id}")
            if len(c["occ"]) != c["n_occ"] or sum(c["sources"].values()) != c["n_occ"]:
                errors.append(f"{std}: chain {c['id']} occurrence count mismatch")
        for level in ("complete", "core"):
            table = complete if level == "complete" else core
            for cell in datasets["sources.json"]["overlap"][std][level]["cells"]:
                for cid in cell["chains"]:
                    if cid not in table:
                        errors.append(f"{std}/{level}: overlap references unknown chain {cid}")
    errors.extend(validate_tabaqat(datasets))
    # Integrity errors of the narrator register, the classifications or the
    # collection list: publishing would count the wrong people.
    for item in datasets["quality.json"].get("blocking", []):
        errors.append(f"blocking [{item['code']}]: {item['message']}")
    return errors


def validate_tabaqat(datasets: dict) -> list[str]:
    """Internal consistency of the Tabaqat datasets (people, routes, levels, annotations)."""
    if "tabaqat.json" not in datasets:
        return []
    errors: list[str] = []
    tab = datasets["tabaqat.json"]
    occ_ids = {o["id"] for o in datasets["occurrences.json"]["occurrences"]}
    narration_ids = {n["id"] for n in datasets["narrations.json"]["narrations"]}
    people = {n["id"]: n for n in tab["narrators"]}
    if len(people) != len(tab["narrators"]):
        errors.append("tabaqat: a narrator ID is listed twice (one person = one ID)")
    population = [n for n in tab["narrators"] if n["occurs"] and n["identity"]["status"] == "accepted"]
    m = tab["metrics"]
    if m["narrators"] != len(population):
        errors.append("tabaqat: identified-narrator metric does not match the narrator list")
    if m["assigned"] != sum(1 for n in population if n["tabaqa"] is not None):
        errors.append("tabaqat: assigned metric does not match the narrator list")
    if m["assigned"] + m["awaiting_classification"] + m["no_generation_in_source"] != m["narrators"]:
        errors.append("tabaqat: assigned + awaiting + no generation in the source != identified narrators")
    groups = tab.get("state_groups", {})
    if m["awaiting_classification"] != sum(m["states"].get(s, 0) for s in groups.get("awaiting", [])):
        errors.append("tabaqat: awaiting-classification metric does not match the classification states")
    if sum(m["states"].values()) != m["narrators"]:
        errors.append("tabaqat: classification states do not sum to the identified narrators")
    # One documentary record = one narration file (two files that repeat one Narration ID are two
    # files; the repetition is reported as a data-quality issue and counted once as evidence).
    n_files = len(datasets["narrations.json"]["narrations"])
    if m["records"] != n_files or len(tab["records"]) != n_files:
        errors.append("tabaqat: documentary-record count differs from the narration records")
    route_ids = {r["id"] for r in tab["routes"]}
    if route_ids != occ_ids or len(tab["routes"]) != len(route_ids):
        errors.append("tabaqat: routes differ from the recorded occurrences")
    if sum(m["routes_by_status"].values()) != len(tab["routes"]):
        errors.append("tabaqat: route statuses do not sum to the routes")
    scheme = tab.get("scheme")
    generations = {t["n"] for t in scheme["tabaqat"]} if scheme else set()
    if scheme and sum(t["narrators"] for t in scheme["tabaqat"]) != m["assigned"]:
        errors.append("tabaqat: generation rows do not sum to the assigned narrators")
    seen_mentions = {pid: 0 for pid in people}
    records_seen: dict[str, set] = {pid: set() for pid in people}
    levels_seen: dict[str, set] = {pid: set() for pid in people}
    unresolved = 0
    for r in tab["routes"]:
        if r["nid"] not in narration_ids:
            errors.append(f"tabaqat: route {r['id']} belongs to unknown record {r['nid']}")
        if len(r["links"]) != max(0, len(r["m"]) - 1):
            errors.append(f"tabaqat: route {r['id']} link count mismatch")
        anchors = [i for i, x in enumerate(r["m"]) if x["ls"] == "anchor"]
        if r["anchored"] != (len(anchors) == 1) or (anchors and r["m"][anchors[0]]["lv"] != 0):
            errors.append(f"tabaqat: route {r['id']} anchor inconsistent")
        if anchors and tab["anchor"] and r["m"][anchors[0]]["id"] != tab["anchor"]["id"]:
            errors.append(f"tabaqat: route {r['id']} is anchored at a mention that is not the anchor")
        for x in r["m"]:
            if x["id"] is not None:
                if x["id"] not in people:
                    errors.append(f"tabaqat: route {r['id']} references unknown narrator {x['id']}")
                    continue
                seen_mentions[x["id"]] += 1
                if r["independent"]:
                    records_seen[x["id"]].add(r["nid"])
                    if x["ls"] in {"exact", "anchor"}:
                        levels_seen[x["id"]].add(x["lv"])
            elif x["k"] == "narrator":
                unresolved += 1
            if x["ls"] == "exact" and (x["lv"] is None or x["lv"] < 1):
                errors.append(f"tabaqat: route {r['id']} has an exact level below 1")
            if x["ls"] not in {"exact", "anchor"} and x["lv"] is not None:
                errors.append(f"tabaqat: route {r['id']} gives a level to a position that is not exact")
        for a in r["ann"]:
            for pos in (a["from"], a["to"]):
                if pos is not None and not 0 <= pos < len(r["m"]):
                    errors.append(f"tabaqat: annotation {a['a']} points outside route {r['id']}")
    if unresolved != m["unresolved_mentions"] or unresolved != len(tab["unresolved"]):
        errors.append("tabaqat: unresolved-mention count mismatch")
    for pid, n in people.items():
        if n["n_mentions"] != seen_mentions[pid]:
            errors.append(f"tabaqat: {pid} mention count mismatch")
        if n["records"] != sorted(records_seen[pid]) or n["n_records"] != len(records_seen[pid]):
            errors.append(f"tabaqat: {pid} linked records mismatch")
        if n["levels"] != sorted(levels_seen[pid]):
            errors.append(f"tabaqat: {pid} observed levels mismatch")
        if n["tabaqa"] is not None and n["tabaqa"] not in generations:
            errors.append(f"tabaqat: {pid} assigned to a generation the scheme does not define")
        if n["tabaqa"] is not None and not any(
                a["status"] == "accepted" and a["quote"] and a["tabaqa"] == n["tabaqa"]
                and scheme and a["scheme"] == scheme["id"] for a in n["assertions"]):
            errors.append(f"tabaqat: {pid} has a ṭabaqa without an accepted, quoted assertion of the scheme shown")
        for rel in n["teachers"] + n["students"] + n["broken_links"]:
            if rel["id"] not in people:
                errors.append(f"tabaqat: {pid} relation to unknown narrator {rel['id']}")
    ann_ids = set()
    for a in tab["annotations"]:
        if a["id"] in ann_ids:
            errors.append(f"tabaqat: annotation id {a['id']} is used twice")
        ann_ids.add(a["id"])
        for t in a["targets"]:
            if t["occurrence"] not in route_ids:
                errors.append(f"tabaqat: annotation {a['id']} targets unknown route {t['occurrence']}")
    for r in tab["routes"]:
        for a in r["ann"]:
            if a["a"] not in ann_ids:
                errors.append(f"tabaqat: route {r['id']} carries unknown annotation {a['a']}")
    profiles = datasets.get("tabaqat_profiles.json", {}).get("profiles", {})
    for pid, n in people.items():
        if (n["profile"] is not None) != (pid in profiles):
            errors.append(f"tabaqat: {pid} profile flag does not match the profile dataset")
    return errors


def write_datasets(datasets: dict, out_dir: Path) -> dict:
    """Write every dataset plus a manifest with content hashes (for cache busting)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.json"):
        stale.unlink()
    manifest = dict(datasets["manifest.json"])
    files = {}
    for name, obj in sorted(datasets.items()):
        if name == "manifest.json":
            continue
        text = dumps(obj)
        data = text.encode("utf-8")
        (out_dir / name).write_bytes(data)
        files[name.removesuffix(".json")] = {
            "path": name,
            "hash": hashlib.sha256(data).hexdigest()[:16],
            "bytes": len(data),
        }
    manifest["files"] = files
    manifest["dataset_version"] = hashlib.sha256(
        "".join(f["hash"] for _, f in sorted(files.items())).encode()).hexdigest()[:16]
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2),
                                           encoding="utf-8")
    return manifest
