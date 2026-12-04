#!/usr/bin/env python3
"""Regenerate every dataset of both dashboards from the repository's research files.

Usage (from the repository root):

    python dashboard/scripts/generate_dashboard_data.py

What is read:

* ``narrations/``  – the narration records (the only source of routes and counts);
* ``narrators/``   – the narrator profiles (biography and criticism, joined by narrator ID);
* the supplementary lists named in ``dashboard/config/collections.toml`` (``muallaq/``,
  ``mursal_reports/``, ``muntaqi_reports/``) – annotations on existing records, never new records;
* every other folder is inventoried, and a file that is not read is reported, not ignored.

The dashboards' own configuration in ``dashboard/config/`` is applied on top: the narrator
register, the sourced ṭabaqa classifications, the list of collections and the source mappings.
Output is written to ``dashboard/data/`` (or ``--out``).

The command exits with status 1 if the generated data is internally inconsistent or if the
register, the classifications or the collection list contain an integrity error (two people under
one ID, an alias accepted for two people, a reference to a narrator who does not exist, …), so a
failing build never replaces the last good deployment.  Unfinished research never fails the build.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from isnad_dashboard.output import tolerant_console, validate, write_datasets  # noqa: E402
from isnad_dashboard.pipeline import generate  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    tolerant_console()
    default_root = SCRIPT_DIR.parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo-root", type=Path, default=default_root, help="repository root (default: %(default)s)")
    parser.add_argument("--narrations", type=Path, help="narrations directory (default: <repo-root>/narrations)")
    parser.add_argument("--config", type=Path, help="dashboard config directory (default: <repo-root>/dashboard/config)")
    parser.add_argument("--out", type=Path, help="output directory (default: <repo-root>/dashboard/data)")
    parser.add_argument("--branch", default=None, help="branch name recorded in the manifest")
    parser.add_argument("--generated-at", default=None, help="override the generation timestamp (ISO 8601)")
    parser.add_argument("--no-history", action="store_true", help="skip the git-history growth chart")
    parser.add_argument("--check", action="store_true", help="validate without writing files")
    args = parser.parse_args(argv)

    root = args.repo_root.resolve()
    narrations = (args.narrations or root / "narrations").resolve()
    config = (args.config or root / "dashboard" / "config").resolve()
    out = (args.out or root / "dashboard" / "data").resolve()

    started = time.time()
    datasets = generate(narrations, root, config, branch=args.branch, generated_at=args.generated_at,
                        include_history=not args.no_history)
    errors = validate(datasets)
    if errors:
        print("Dashboard data failed internal validation:", file=sys.stderr)
        for err in errors[:50]:
            print(f"  - {err}", file=sys.stderr)
        return 1

    manifest = datasets["manifest.json"]
    if not args.check:
        manifest = write_datasets(datasets, out)
    s_c = datasets["summary.json"]["confirmed"]
    s_p = datasets["summary.json"]["provisional"]
    q = datasets["quality.json"]["counts"]["by_severity"]
    print(f"Narration files parsed:        {manifest['counts']['records_parsed']} "
          f"(of {manifest['counts']['narration_files']} narration files; {manifest['counts']['readme_files']} README files)")
    print(f"Isnād occurrences (counted):   {s_c['occurrences']} (recorded routes: {s_c['occurrences_recorded']})")
    print(f"Unique complete isnāds:        {s_c['unique_complete']} confirmed / {s_p['unique_complete']} provisional")
    print(f"Unique core routes:            {s_c['unique_core']} confirmed / {s_p['unique_core']} provisional")
    print(f"Classified occurrences:        {s_c['occurrences_classified']} confirmed / {s_p['occurrences_classified']} provisional")
    print(f"Sources:                       {manifest['counts']['sources']}")
    print(f"Data-quality issues:           {q.get('error', 0)} errors, {q.get('warning', 0)} warnings, {q.get('info', 0)} notes")
    t = datasets["tabaqat.json"]["metrics"]
    by_status = t["routes_by_status"]
    print(f"Identified narrators:          {t['narrators']} people ({t['mentions']['resolved']} resolved mentions; "
          f"{t['unresolved_mentions']} unresolved mention{'' if t['unresolved_mentions'] == 1 else 's'} kept apart)")
    print(f"Ṭabaqa classification:         {t['assigned']} assigned, {t['awaiting_classification']} awaiting, "
          f"{t['no_generation_in_source']} with no generation in the source")
    print(f"Routes and levels:             {t['routes']} routes ({t['routes_independent']} independent, {t['routes_borrowed']} reproduced); "
          f"{by_status.get('exact', 0)} with exact levels, {by_status.get('partial', 0)} exact up to a break, "
          f"{by_status.get('unanchored', 0)} without an anchor")
    print(f"Supplementary annotations:     {sum(t['annotations'].values())} on {t['annotated_records']} records "
          f"({', '.join(f'{k} {v}' for k, v in sorted(t['annotations'].items()))}); documentary records: {t['records']}")
    if not args.check:
        print(f"Wrote {len(manifest['files']) + 1} files to {out} in {time.time() - started:.1f}s "
              f"(dataset version {manifest['dataset_version']})")
    else:
        print("Validation passed (no files written).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
