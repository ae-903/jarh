"""Isnād deduplication and statistics.

Terminology used throughout the generated data:

occurrence
    One linear transmission chain recorded in a narration file (a route of the
    Isnad Flow; coupled narrators are expanded into separate routes).
counted occurrence
    An occurrence that is an independent attestation.  Excluded: chains that a
    record explicitly borrows from another record (e.g. Mishkāt reproducing
    Muslim's chain) and duplicate files of the same narration ID.
complete isnād (canonical chain)
    The ordered sequence of narrator identities of an occurrence exactly as
    recorded (collector first), with citation links marked.  Identical sequences
    are one unique complete isnād regardless of book, file or folder.
core route
    The complete isnād with the documented compiler-side segment removed (the
    collector(s) that each record's own numbered chain of transmission excludes).
    A leading gap marker is kept when the removed segment contained a gap.
classified occurrence
    Complete (no gap/omission), free of unnamed/descriptive references and with
    every narrator resolved under the chosen identity standard.
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass

from .identity import IdentityResult
from .records import NarrationRecord, Route
from .text import short_hash

STANDARDS = ("confirmed", "provisional")
INCOMPLETE_FLAGS = {"gap", "contextual", "not-reproduced"}
UNRESOLVED_REF_FLAGS = {"anonymous-narrator", "descriptor"}
ABBREVIATED_FLAGS = {"citation-link", "cited-route"}
RELATION_PRIORITY = [
    "same-core-different-compiler-side",
    "contained-at-collector-end",
    "contained-at-authority-end",
    "differs-by-one-narrator",
    "common-ending",
    "common-beginning",
    "shared-intermediate-segment",
]
RELATION_LABELS = {
    "same-core-different-compiler-side": "Same core route; differ only in the documented compiler-side segment",
    "contained-at-collector-end": "One chain extends the other at the collector end (contains it as its terminal segment)",
    "contained-at-authority-end": "One chain stops earlier at the authority end (e.g. mursal vs. connected)",
    "differs-by-one-narrator": "Differ by exactly one narrator (substitution, insertion or omission)",
    "common-ending": "Share a common ending (≥ 2 narrators) but differ earlier",
    "common-beginning": "Share a common beginning (≥ 2 narrators) but diverge later",
    "shared-intermediate-segment": "Share an intermediate segment (≥ 2 narrators)",
}


@dataclass
class Occurrence:
    route: Route
    record: NarrationRecord
    source_id: str
    counted: bool
    excluded_reason: str | None
    cids: list[str]
    pids: list[str]
    links: list[str]                # link markers between positions: ">" or "~" (citation)


def _median(values):
    return statistics.median(values) if values else None


def _mean(values):
    return round(sum(values) / len(values), 3) if values else None


def chain_key(ids: list[str], links: list[str]) -> str:
    out = []
    for i, ident in enumerate(ids):
        if i:
            out.append(links[i - 1])
        out.append(ident)
    return "".join(out)


def build_occurrences(records: list[NarrationRecord], record_source: dict[str, str],
                      ir: IdentityResult) -> tuple[list[Occurrence], list[dict]]:
    issues: list[dict] = []
    seen_ids: dict[str, str] = {}
    duplicate_paths: set[str] = set()
    for rec in records:
        if rec.narration_id in seen_ids:
            duplicate_paths.add(rec.path)
            issues.append({"code": "duplicate-narration-id", "severity": "warning", "category": "data-error",
                           "narration_id": rec.narration_id, "path": rec.path,
                           "message": f"Narration ID {rec.narration_id} is also used by {seen_ids[rec.narration_id]}; "
                                      "this file is treated as a second reference to the same source occurrence and is not counted again."})
        else:
            seen_ids[rec.narration_id] = rec.path
    occs: list[Occurrence] = []
    for rec in records:
        for route in rec.routes:
            counted, reason = True, None
            if rec.path in duplicate_paths:
                counted, reason = False, "duplicate record of an already counted narration ID"
            elif "borrowed-chain" in route.flags:
                existing = [b for b in route.borrowed_from if b in seen_ids]
                if existing:
                    counted = False
                    reason = ("chain reproduced from " + ", ".join(existing) +
                              " (same underlying source occurrence; counted once under that record)")
                else:
                    issues.append({"code": "borrowed-chain-unresolved", "severity": "warning", "category": "needs-review",
                                   "narration_id": rec.narration_id, "path": rec.path,
                                   "message": f"Route {route.route_no} is described as taken from another narration, "
                                              "but the referenced record is not in the collection; it is counted."})
            cids = [ir.confirmed[(route.occurrence_id, m.position)] for m in route.mentions]
            pids = [ir.provisional[(route.occurrence_id, m.position)] for m in route.mentions]
            links = [("~" if m.element.citation else ">") for m in route.mentions[:-1]]
            occs.append(Occurrence(route=route, record=rec, source_id=record_source[rec.path], counted=counted,
                                   excluded_reason=reason, cids=cids, pids=pids, links=links))
    return occs, issues


class Analysis:
    """Computes every dataset for one identity standard."""

    def __init__(self, occs: list[Occurrence], ir: IdentityResult, standard: str):
        self.occs = occs
        self.ir = ir
        self.standard = standard
        self.prov_unresolved = {a["id"] for a in ir.ambiguous if a["candidate_count"] > 0}
        self.counted = [o for o in occs if o.counted]
        self.info: dict[str, dict] = {}
        for o in occs:
            self.info[o.route.occurrence_id] = self._classify(o)

    # ------------------------------------------------------------------ #
    def ids(self, o: Occurrence) -> list[str]:
        return o.cids if self.standard == "confirmed" else o.pids

    def _classify(self, o: Occurrence) -> dict:
        route = o.route
        kinds = [m.element.kind for m in route.mentions]
        incomplete = bool(route.flags & INCOMPLETE_FLAGS)
        unresolved_ref = bool(route.flags & UNRESOLVED_REF_FLAGS)
        abbreviated = bool(route.flags & ABBREVIATED_FLAGS)
        unresolved_ids = []
        for m, cid in zip(route.mentions, o.cids):
            if m.element.kind != "narrator":
                continue
            ident = self.ir.identities[cid]
            if self.standard == "confirmed" and ident.kind == "scoped":
                unresolved_ids.append(m.position)
            if self.standard == "provisional" and cid in self.prov_unresolved:
                unresolved_ids.append(m.position)
        ids = self.ids(o)
        links = o.links
        complete_key = chain_key(ids, links)
        core_key = None
        core_ids = None
        core_links = None
        if route.boundary is not None:
            b = route.boundary
            core_ids = list(ids[b:])
            core_links = list(links[b:])
            if any(kinds[i] == "gap" for i in range(min(b, len(kinds)))):
                core_ids = ["GAP"] + core_ids
                core_links = [">"] + core_links
            if core_ids:
                core_key = chain_key(core_ids, core_links)
        length = sum(1 for k in kinds if k in {"narrator", "anonymous"})
        core_length = None
        if route.boundary is not None:
            core_length = sum(1 for k in kinds[route.boundary:] if k in {"narrator", "anonymous"})
        classified = not incomplete and not unresolved_ref and not unresolved_ids and length >= 2
        prefix = "CH" if self.standard == "confirmed" else "PCH"
        cprefix = "CR" if self.standard == "confirmed" else "PCR"
        return {
            "complete_key": complete_key,
            "chain_id": f"{prefix}-{short_hash(complete_key)}",
            "core_key": core_key,
            "core_id": f"{cprefix}-{short_hash(core_key)}" if core_key else None,
            "core_ids": core_ids,
            "core_links": core_links,
            "incomplete": incomplete,
            "unresolved_reference": unresolved_ref,
            "abbreviated": abbreviated,
            "unresolved_identity_positions": unresolved_ids,
            "classified": classified,
            "length": length,
            "core_length": core_length,
        }

    # ------------------------------------------------------------------ #
    def chains(self, level: str) -> dict[str, dict]:
        """Unique chains (``level`` = 'complete' or 'core') over counted occurrences."""
        out: dict[str, dict] = {}
        id_field = "chain_id" if level == "complete" else "core_id"
        for o in self.counted:
            info = self.info[o.route.occurrence_id]
            cid = info[id_field]
            if not cid:
                continue
            entry = out.get(cid)
            if entry is None:
                if level == "complete":
                    seq = self.ids(o)
                    links = o.links
                else:
                    seq = info["core_ids"]
                    links = info["core_links"]
                entry = out[cid] = {
                    "id": cid, "level": level, "standard": self.standard,
                    "sequence": list(seq), "links": list(links)[: max(0, len(seq) - 1)],
                    "length": info["length"] if level == "complete" else info["core_length"],
                    "occurrences": [], "narrations": set(), "sources": Counter(), "folders": set(),
                    "classified": True, "incomplete": False, "abbreviated": False,
                    "unresolved_reference": False, "identity_unresolved": False,
                    "example": o.route.occurrence_id,
                }
            entry["occurrences"].append(o.route.occurrence_id)
            entry["narrations"].add(o.record.narration_id)
            entry["sources"][o.source_id] += 1
            entry["folders"].add(o.record.folder)
            entry["classified"] &= info["classified"]
            entry["incomplete"] |= info["incomplete"]
            entry["abbreviated"] |= info["abbreviated"]
            entry["unresolved_reference"] |= info["unresolved_reference"]
            entry["identity_unresolved"] |= bool(info["unresolved_identity_positions"])
        for entry in out.values():
            n_occ = len(entry["occurrences"])
            n_src = len(entry["sources"])
            entry["occurrence_count"] = n_occ
            entry["source_count"] = n_src
            entry["narration_count"] = len(entry["narrations"])
            entry["repeated_within_source"] = any(c > 1 for c in entry["sources"].values())
            entry["cross_source"] = n_src > 1
            entry["exclusive_source"] = next(iter(entry["sources"])) if n_src == 1 else None
            if n_occ == 1:
                entry["duplicate_class"] = "single occurrence"
            elif entry["classified"]:
                entry["duplicate_class"] = ("confirmed duplicate across sources" if n_src > 1
                                            else "confirmed duplicate within one source")
            else:
                entry["duplicate_class"] = "repeated (contains unresolved elements)"
            entry["completeness"] = ("incomplete" if entry["incomplete"] else
                                     "unresolved reference" if entry["unresolved_reference"] else
                                     "identity unresolved" if entry["identity_unresolved"] else
                                     "abbreviated (cited)" if entry["abbreviated"] else "complete")
        return out

    # ------------------------------------------------------------------ #
    def summary(self, complete: dict[str, dict], core: dict[str, dict], records: list[NarrationRecord]) -> dict:
        counted = self.counted
        infos = [self.info[o.route.occurrence_id] for o in counted]
        classified = [o for o in counted if self.info[o.route.occurrence_id]["classified"]]
        uniq_all = len(complete)
        uniq_classified = len({self.info[o.route.occurrence_id]["chain_id"] for o in classified})
        dup_occ = len(classified) - uniq_classified
        per_record = Counter(o.record.narration_id for o in counted)
        per_record_unique = defaultdict(set)
        for o in counted:
            per_record_unique[o.record.narration_id].add(self.info[o.route.occurrence_id]["chain_id"])
        lengths = [(i["length"], o.route.occurrence_id) for i, o in zip(infos, counted) if i["length"]]
        length_values = [l for l, _ in lengths]
        cross = [c for c in complete.values() if c["cross_source"]]
        excl = [c for c in complete.values() if not c["cross_source"]]
        src_dist = Counter(min(c["source_count"], 4) for c in complete.values())
        within_dup = sum(cnt - 1 for c in complete.values() for cnt in c["sources"].values() if cnt > 1)
        # Transmission relationships (consecutive named transmitters, no gap, no citation link).
        rel_total = 0
        rel_distinct = set()
        for o in counted:
            ids = self.ids(o)
            for i in range(len(ids) - 1):
                a, b = o.route.mentions[i], o.route.mentions[i + 1]
                if a.element.kind in {"narrator", "anonymous"} and b.element.kind in {"narrator", "anonymous"} and o.links[i] == ">":
                    rel_total += 1
                    rel_distinct.add((ids[i], ids[i + 1]))
        core_counted = [o for o in counted if self.info[o.route.occurrence_id]["core_id"]]
        core_classified = [o for o in core_counted if self.info[o.route.occurrence_id]["classified"]]
        core_uniq_classified = len({self.info[o.route.occurrence_id]["core_id"] for o in core_classified})
        core_groups = defaultdict(set)
        for o in counted:
            info = self.info[o.route.occurrence_id]
            if info["core_id"]:
                core_groups[info["core_id"]].add(info["chain_id"])
        compiler_only = sum(len(v) for v in core_groups.values() if len(v) > 1)
        records_with_isnad = sum(1 for r in records if any(o.record is r for o in counted))
        ident_kinds = Counter(self.ir.identities[i].kind for o in counted for i in o.cids)
        narrator_ids_conf = {i for o in counted for i, m in zip(o.cids, o.route.mentions) if m.element.kind == "narrator"}
        narrator_ids_prov = {i for o in counted for i, m in zip(o.pids, o.route.mentions) if m.element.kind == "narrator"}
        shared_conf = {i for i in narrator_ids_conf if self.ir.identities[i].kind == "shared"}
        scoped_conf = {i for i in narrator_ids_conf if self.ir.identities[i].kind == "scoped"}
        shortest = min(lengths) if lengths else None
        longest = max(lengths) if lengths else None
        out = {
            "standard": self.standard,
            "narrations": len(records),
            "narrations_with_isnad": records_with_isnad,
            "narrations_without_isnad": sum(1 for r in records if not r.routes),
            "narrations_only_borrowed": sum(1 for r in records if r.routes and not any(o.record is r for o in counted)),
            "narrations_single_isnad": sum(1 for n in per_record.values() if n == 1),
            "narrations_multiple_isnad": sum(1 for n in per_record.values() if n > 1),
            "occurrences_recorded": len(self.occs),
            "occurrences_excluded": len(self.occs) - len(counted),
            "occurrences": len(counted),
            "occurrences_classified": len(classified),
            "occurrences_unresolved": len(counted) - len(classified),
            "occurrences_incomplete": sum(1 for i in infos if i["incomplete"]),
            "occurrences_unresolved_reference": sum(1 for i in infos if i["unresolved_reference"]),
            "occurrences_identity_unresolved": sum(1 for i in infos if i["unresolved_identity_positions"] and not i["incomplete"] and not i["unresolved_reference"]),
            "occurrences_abbreviated": sum(1 for i in infos if i["abbreviated"]),
            "unique_complete": uniq_all,
            "unique_complete_classified": uniq_classified,
            "unique_complete_unresolved": uniq_all - uniq_classified,
            "duplicate_occurrences": dup_occ,
            "duplicate_occurrences_all": len(counted) - uniq_all,
            "duplication_rate": round(100 * dup_occ / len(classified), 2) if classified else None,
            "unique_chain_ratio": round(100 * uniq_classified / len(classified), 2) if classified else None,
            "distinct_once": sum(1 for c in complete.values() if c["occurrence_count"] == 1),
            "distinct_repeated": sum(1 for c in complete.values() if c["occurrence_count"] > 1),
            "distinct_sources_1": src_dist.get(1, 0),
            "distinct_sources_2": src_dist.get(2, 0),
            "distinct_sources_3": src_dist.get(3, 0),
            "distinct_sources_4plus": src_dist.get(4, 0),
            "cross_source_chains": len(cross),
            "cross_source_occurrences": sum(c["occurrence_count"] for c in cross),
            "additional_source_attestations": sum(c["source_count"] - 1 for c in cross),
            "source_exclusive_chains": len(excl),
            "repeated_within_source_chains": sum(1 for c in complete.values() if c["repeated_within_source"]),
            "repeated_within_source_occurrences": within_dup,
            "repeated_across_sources_chains": len(cross),
            "occurrences_with_core": len(core_counted),
            "occurrences_core_undetermined": len(counted) - len(core_counted),
            "unique_core": len(core),
            "unique_core_classified": core_uniq_classified,
            "core_duplicate_occurrences": len(core_classified) - core_uniq_classified,
            "chains_differing_only_compiler_side": compiler_only,
            "narrators_identified": len(shared_conf) if self.standard == "confirmed" else len(narrator_ids_prov),
            "narrators_unresolved_references": len(scoped_conf) if self.standard == "confirmed" else len(
                {i for i in narrator_ids_conf if i in self.prov_unresolved}),
            "anonymous_references": ident_kinds.get("anonymous", 0),
            "relationships_total": rel_total,
            "relationships_distinct": len(rel_distinct),
            "length_mean": _mean(length_values),
            "length_median": _median(length_values),
            "length_min": shortest[0] if shortest else None,
            "length_min_example": shortest[1] if shortest else None,
            "length_max": longest[0] if longest else None,
            "length_max_example": longest[1] if longest else None,
            "occurrences_per_narration": _mean(list(per_record.values())),
            "unique_per_narration": _mean([len(v) for v in per_record_unique.values()]),
            "occurrences_per_unique": round(len(counted) / uniq_all, 3) if uniq_all else None,
        }
        return out

    # ------------------------------------------------------------------ #
    def overlaps(self, complete: dict[str, dict], core: dict[str, dict], max_pairs: int = 4000) -> dict:
        chains = sorted(complete.values(), key=lambda c: c["id"])
        seqs = {c["id"]: [x for x in c["sequence"]] for c in chains}
        occ_core = {}
        for o in self.counted:
            info = self.info[o.route.occurrence_id]
            occ_core.setdefault(info["chain_id"], info["core_id"])
        edge_index = defaultdict(set)
        for cid, seq in seqs.items():
            for a, b in zip(seq, seq[1:]):
                if a != "GAP" and b != "GAP":
                    edge_index[(a, b)].add(cid)
        pairs = set()
        for members in edge_index.values():
            ms = sorted(members)
            if len(ms) > 400:
                ms = ms[:400]
            for i in range(len(ms)):
                for j in range(i + 1, len(ms)):
                    pairs.add((ms[i], ms[j]))
        counts = Counter()
        primary_counts = Counter()
        rows = []
        for a, b in sorted(pairs):
            sa, sb = seqs[a], seqs[b]
            rels = []
            if occ_core.get(a) and occ_core.get(a) == occ_core.get(b):
                rels.append("same-core-different-compiler-side")
            if len(sa) != len(sb):
                short, long_ = (sa, sb) if len(sa) < len(sb) else (sb, sa)
                if long_[-len(short):] == short:
                    rels.append("contained-at-collector-end")
                if long_[: len(short)] == short:
                    rels.append("contained-at-authority-end")
            if _edit_distance_one(sa, sb):
                rels.append("differs-by-one-narrator")
            lcs_suffix = _common_suffix(sa, sb)
            lcs_prefix = _common_prefix(sa, sb)
            if lcs_suffix >= 2 and "contained-at-collector-end" not in rels:
                rels.append("common-ending")
            if lcs_prefix >= 2 and "contained-at-authority-end" not in rels:
                rels.append("common-beginning")
            seg_len, seg_a, seg_b = _longest_common_segment(sa, sb)
            if seg_len >= 2 and not (seg_a == 0 and seg_b == 0) and not (
                    seg_a + seg_len == len(sa) and seg_b + seg_len == len(sb)):
                rels.append("shared-intermediate-segment")
            if not rels:
                continue
            for r in rels:
                counts[r] += 1
            primary = min(rels, key=RELATION_PRIORITY.index)
            primary_counts[primary] += 1
            rows.append({"a": a, "b": b, "relations": rels, "primary": primary,
                         "shared_length": seg_len, "common_prefix": lcs_prefix, "common_suffix": lcs_suffix})
        rows.sort(key=lambda r: (RELATION_PRIORITY.index(r["primary"]), -r["shared_length"], r["a"], r["b"]))
        # Most widely shared contiguous segments (length >= 3), by number of distinct chains.
        seg_counter = Counter()
        for cid, seq in seqs.items():
            seen = set()
            for n in range(3, min(len(seq), 9) + 1):
                for i in range(len(seq) - n + 1):
                    seg = tuple(seq[i:i + n])
                    if "GAP" in seg or any(s.startswith(("U-", "A-", "D-", "G-")) for s in seg):
                        continue
                    seen.add(seg)
            for seg in seen:
                seg_counter[seg] += 1
        top_segments = [{"sequence": list(seg), "chains": cnt, "length": len(seg)}
                        for seg, cnt in seg_counter.items() if cnt >= 2]
        top_segments.sort(key=lambda s: (-s["chains"], -s["length"], s["sequence"]))
        # Keep only maximal segments among the top list (drop sub-segments with the same count).
        maximal = []
        for seg in top_segments:
            if any(seg["chains"] == m["chains"] and _is_subsequence_contiguous(seg["sequence"], m["sequence"]) for m in maximal):
                continue
            maximal.append(seg)
            if len(maximal) >= 60:
                break
        return {
            "pair_count": len(rows),
            "relation_counts": dict(counts),
            "primary_counts": dict(primary_counts),
            "labels": RELATION_LABELS,
            "pairs": rows[:max_pairs],
            "pairs_truncated": len(rows) > max_pairs,
            "top_segments": maximal,
        }

    # ------------------------------------------------------------------ #
    def sources(self, complete: dict[str, dict], core: dict[str, dict], source_meta: dict) -> dict:
        per = {}
        occ_by_src = defaultdict(list)
        for o in self.counted:
            occ_by_src[o.source_id].append(o)
        recs_by_src = defaultdict(set)
        for o in self.occs:
            recs_by_src[o.source_id].add(o.record.narration_id)
        for sid in sorted(set(occ_by_src) | set(source_meta)):
            occs = occ_by_src.get(sid, [])
            infos = [self.info[o.route.occurrence_id] for o in occs]
            chain_ids = Counter(i["chain_id"] for i in infos)
            core_ids = Counter(i["core_id"] for i in infos if i["core_id"])
            shared = [c for c in chain_ids if complete[c]["cross_source"]]
            exclusive = [c for c in chain_ids if not complete[c]["cross_source"]]
            core_shared = [c for c in core_ids if core[c]["cross_source"]]
            narrators = {i for o in occs for i, m in zip(self.ids(o), o.route.mentions)
                         if m.element.kind == "narrator"}
            lengths = [i["length"] for i in infos if i["length"]]
            per[sid] = {
                "source_id": sid,
                "narrations": len(source_meta.get(sid, {}).get("records", [])) or len(recs_by_src.get(sid, [])),
                "occurrences": len(occs),
                "unique_complete": len(chain_ids),
                "unique_core": len(core_ids),
                "repeated_within": sum(1 for c, n in chain_ids.items() if n > 1),
                "shared_chains": len(shared),
                "exclusive_chains": len(exclusive),
                "shared_pct": round(100 * len(shared) / len(chain_ids), 1) if chain_ids else None,
                "core_shared": len(core_shared),
                "core_exclusive": len(core_ids) - len(core_shared),
                "core_shared_pct": round(100 * len(core_shared) / len(core_ids), 1) if core_ids else None,
                "narrators": len(narrators),
                "length_mean": _mean(lengths),
                "incomplete_or_unresolved": sum(1 for i in infos if not i["classified"]),
                "classified": sum(1 for i in infos if i["classified"]),
                "contribution": len(exclusive),
                "contribution_pct": round(100 * len(exclusive) / len(complete), 2) if complete else None,
                "chains": sorted(chain_ids),
                "cores": sorted(core_ids),
            }
        matrices = {}
        for level, table in (("complete", complete), ("core", core)):
            by_src = defaultdict(set)
            for c in table.values():
                for s in c["sources"]:
                    by_src[s].add(c["id"])
            cells = []
            srcs = sorted(by_src)
            for i, s in enumerate(srcs):
                for t in srcs[i + 1:]:
                    shared = by_src[s] & by_src[t]
                    if shared:
                        union = by_src[s] | by_src[t]
                        cells.append({"a": s, "b": t, "shared": len(shared),
                                      "jaccard": round(len(shared) / len(union), 4), "chains": sorted(shared)})
            combos = Counter(tuple(sorted(c["sources"])) for c in table.values())
            upset = [{"sources": list(k), "chains": v, "size": len(k)} for k, v in combos.items()]
            upset.sort(key=lambda x: (-x["chains"], -x["size"], x["sources"]))
            matrices[level] = {"cells": cells, "sizes": {s: len(v) for s, v in by_src.items()},
                               "upset": upset[:80]}
        return {"per_source": per, "overlap": matrices}

    # ------------------------------------------------------------------ #
    def narrators(self, complete: dict[str, dict]) -> dict[str, dict]:
        stats: dict[str, dict] = {}
        for o in self.counted:
            info = self.info[o.route.occurrence_id]
            ids = self.ids(o)
            for idx, (ident, m) in enumerate(zip(ids, o.route.mentions)):
                if m.element.kind == "gap":
                    continue
                st = stats.setdefault(ident, {"appearances": 0, "chains": set(), "narrations": set(),
                                              "sources": set(), "teachers": Counter(), "students": Counter(),
                                              "citation_links": Counter(), "positions": Counter(), "occurrences": []})
                st["appearances"] += 1
                st["chains"].add(info["chain_id"])
                st["narrations"].add(o.record.narration_id)
                st["sources"].add(o.source_id)
                st["occurrences"].append(o.route.occurrence_id)
                st["positions"]["compiler-side" if m.role == "compiler-side" else "chain"] += 1
                if idx + 1 < len(ids) and o.route.mentions[idx + 1].element.kind != "gap":
                    (st["teachers"] if o.links[idx] == ">" else st["citation_links"])[ids[idx + 1]] += 1
                if idx > 0 and o.route.mentions[idx - 1].element.kind != "gap" and o.links[idx - 1] == ">":
                    st["students"][ids[idx - 1]] += 1
        return stats


def _common_prefix(a, b) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _common_suffix(a, b) -> int:
    return _common_prefix(a[::-1], b[::-1])


def _longest_common_segment(a, b) -> tuple[int, int, int]:
    best = (0, 0, 0)
    prev = [0] * (len(b) + 1)
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1] and a[i - 1] != "GAP":
                cur[j] = prev[j - 1] + 1
                if cur[j] > best[0]:
                    best = (cur[j], i - cur[j], j - cur[j])
        prev = cur
    return best


def _edit_distance_one(a, b) -> bool:
    if a == b:
        return False
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    if abs(len(a) - len(b)) != 1:
        return False
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    for i in range(len(long_)):
        if long_[:i] + long_[i + 1:] == short:
            return True
    return False


def _is_subsequence_contiguous(small, big) -> bool:
    n = len(small)
    return any(big[i:i + n] == small for i in range(len(big) - n + 1))
