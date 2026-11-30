#!/usr/bin/env python3
"""Regenerate every dashboard dataset from the narrations/ directory.

Usage (from the repository root):

    python dashboard/scripts/generate_dashboard_data.py

Only ``narrations/`` is read as data.  The dashboard's own configuration in
``dashboard/config/`` (narrator identity register, source mappings) is applied
on top.  Output is written to ``dashboard/data/`` (or ``--out``).  The command
exits with status 1 if the generated data is internally inconsistent, so a
failing build never replaces the last good deployment.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from isnad_dashboard.output import validate, write_datasets  # noqa: E402
from isnad_dashboard.pipeline import generate  # noqa: E402


def main(argv: list[str] | None = None) -> int:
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
    if not args.check:
        print(f"Wrote {len(manifest['files']) + 1} files to {out} in {time.time() - started:.1f}s "
              f"(dataset version {manifest['dataset_version']})")
    else:
        print("Validation passed (no files written).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
