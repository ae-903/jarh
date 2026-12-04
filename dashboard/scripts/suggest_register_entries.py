#!/usr/bin/env python3
"""Suggest narrator-register entries for the mentions that are not yet resolved.

    python3 dashboard/scripts/suggest_register_entries.py               # every unresolved mention
    python3 dashboard/scripts/suggest_register_entries.py --record MKB-55
    python3 dashboard/scripts/suggest_register_entries.py --next-id     # only the next free narrator ID

Nothing is written.  For every name form in the chains that the register
(``dashboard/config/narrator_identities.toml``) does not cover, the script prints where the
form occurs, the candidates the register offers and ready-to-paste TOML stanzas.  A researcher
decides who is meant, adds the evidence and pastes the stanza into the register; the next
build then counts the mention under that person's permanent ID.

The script never decides an identification itself: candidates are suggestions (a proposed
entry, the same form scoped to another record, the same spelling apart from diacritics, an
identical Arabic name, a compatible fuller name).  Similar spelling is not evidence.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from isnad_dashboard.output import tolerant_console  # noqa: E402
from isnad_dashboard.pipeline import generate  # noqa: E402
from isnad_dashboard.text import strict_key  # noqa: E402

FIRST_UNPROFILED = 100001      # narrators without a profile in narrators/ are numbered from N100001


def toml_string(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def toml_list(values) -> str:
    return "[" + ", ".join(toml_string(v) for v in values) + "]"


def next_free_id(narrators: list[dict]) -> int:
    """Smallest unused number after every ID ever given (retired IDs are never re-used)."""
    used = [FIRST_UNPROFILED - 1]
    for n in narrators:
        for ident in [n["id"], *n["identity"].get("former_ids", [])]:
            m = re.fullmatch(r"N(\d{6})", ident)
            if m and int(m.group(1)) >= FIRST_UNPROFILED:
                used.append(int(m.group(1)))
    return max(used) + 1


def group_unresolved(rows: list[dict]) -> list[dict]:
    """One group per written form: its records, places and the candidates offered for it."""
    groups: dict[str, dict] = {}
    for row in rows:
        g = groups.setdefault(strict_key(row["form"]), {"form": row["form"], "arabic": [], "records": [], "places": [],
                                                       "candidates": {}, "reasons": []})
        if row.get("arabic") and row["arabic"] not in g["arabic"]:
            g["arabic"].append(row["arabic"])
        if row["nid"] not in g["records"]:
            g["records"].append(row["nid"])
        if row["reason"] not in g["reasons"]:
            g["reasons"].append(row["reason"])
        between = " — between ".join([""] + [" and ".join(x for x in (row.get("prev"), row.get("next")) if x)]) \
            if (row.get("prev") or row.get("next")) else ""
        g["places"].append(f"{row['route']} position {row['pos'] + 1} ({row['path']}:{row['line']}){between}")
        for c in row["candidates"]:
            g["candidates"].setdefault(c["id"], {"id": c["id"], "name": c["name"], "reasons": [], "records": []})
            cand = g["candidates"][c["id"]]
            if c["reason"] not in cand["reasons"]:
                cand["reasons"].append(c["reason"])
            if row["nid"] not in cand["records"]:
                cand["records"].append(row["nid"])
    return sorted(groups.values(), key=lambda g: (-len(g["places"]), g["form"]))


def stanzas(group: dict, new_id: str) -> list[str]:
    out: list[str] = []
    letter = iter("ABCDEFGH")
    for cand in group["candidates"].values():
        out += [
            f"# Option {next(letter)} — the mention is {cand['id']} ({cand['name']}).",
            f"#   Why it is offered: {'; '.join(cand['reasons'])}.",
            f"#   Paste under the [[identity]] whose id = \"{cand['id']}\" (or, if that block is already there with",
            "#   status = \"proposed\", change its status to \"accepted\" and complete the evidence):",
            "  [[identity.scoped]]",
            f"  forms = {toml_list([group['form']])}",
            f"  records = {toml_list(cand['records'])}",
            '  status = "accepted"',
            '  basis = "editorial"          # or "record" / "parallel-route": see the header of the register',
            '  evidence = "…"                # the record, the parallel route or the biographical source that shows it',
            "",
        ]
    out += [
        f"# Option {next(letter)} — a person who is not in the register yet (next free ID: {new_id}).",
        "[[identity]]",
        f'id = "{new_id}"',
        'name = "…"                      # the fuller, unambiguous name',
    ]
    if group["arabic"]:
        out.append(f"arabic = {toml_string(group['arabic'][0])}")
    out += [
        'status = "accepted"             # "proposed" lists the person as a candidate without counting him',
        'basis = "editorial"',
        'evidence = "…"',
        "  [[identity.scoped]]",
        f"  forms = {toml_list([group['form']])}",
        f"  records = {toml_list(group['records'])}",
        '  evidence = "…"',
        "",
    ]
    return out


def main(argv: list[str] | None = None) -> int:
    tolerant_console()
    default_root = SCRIPT_DIR.parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo-root", type=Path, default=default_root, help="repository root (default: %(default)s)")
    parser.add_argument("--config", type=Path, help="dashboard config directory (default: <repo-root>/dashboard/config)")
    parser.add_argument("--record", action="append", default=[], metavar="ID",
                        help="only the mentions of this narration record (may be repeated)")
    parser.add_argument("--next-id", action="store_true", help="print the next free narrator ID and stop")
    args = parser.parse_args(argv)

    root = args.repo_root.resolve()
    config = (args.config or root / "dashboard" / "config").resolve()
    datasets = generate(root / "narrations", root, config, include_history=False,
                        commit={"sha": None, "short": None, "date": None, "subject": None, "url": None})
    tab = datasets["tabaqat.json"]
    number = next_free_id(tab["narrators"])
    if args.next_id:
        print(f"N{number:06d}")
        return 0

    blocking = datasets["quality.json"].get("blocking", [])
    if blocking:
        print(f"# The register has {len(blocking)} blocking error(s); correct them first (nothing is published meanwhile):")
        for item in blocking:
            print(f"#   - [{item['code']}] {item['message']}")
        print()

    wanted = set(args.record)
    rows = [r for r in tab["unresolved"] if not wanted or r["nid"] in wanted]
    unknown = sorted(wanted - {r["id"] for r in tab["records"]})
    if unknown:
        print(f"# Not a narration record of this repository: {', '.join(unknown)}", file=sys.stderr)
    groups = group_unresolved(rows)
    m = tab["metrics"]["mentions"]
    print(f"# {m['resolved']} narrator mentions are resolved; {len(tab['unresolved'])} are not"
          + (f" ({len(rows)} in the selected record(s))" if wanted else "") + ".")
    if not groups:
        print("# Nothing to suggest.")
        return 0
    print("# Each block below is one written form.  Choose ONE option, complete the evidence, and paste it into")
    print("# dashboard/config/narrator_identities.toml.  If the form denotes different people in different records,")
    print("# make one stanza per person and split the records between them.  Then run the build to check the result.\n")
    for g in groups:
        print("#" + "-" * 99)
        print(f"# “{g['form']}”" + (f"  ·  {' / '.join(g['arabic'])}" if g["arabic"] else "")
              + f"  ·  {len(g['places'])} mention(s) in {len(g['records'])} record(s)")
        print(f"# Why it is unresolved: {'; '.join(g['reasons'])}.")
        for place in g["places"]:
            print(f"#   {place}")
        print("\n".join(stanzas(g, f"N{number:06d}")))
        number += 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
