"""Deterministic JSON output and internal-consistency validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .analysis import STANDARDS


class ValidationError(Exception):
    pass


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
