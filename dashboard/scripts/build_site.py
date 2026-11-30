#!/usr/bin/env python3
"""Assemble the static dashboard website (for GitHub Pages or any static host).

    python dashboard/scripts/build_site.py            # regenerate data, then build dashboard/_site
    python dashboard/scripts/build_site.py --no-generate --out /tmp/site

Every JavaScript/CSS reference receives a ``?v=<version>`` suffix derived from
the dataset and the static files, so browsers always fetch the files that
belong to the deployed dataset (the data files themselves are versioned by
their content hash through manifest.json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DASHBOARD = SCRIPT_DIR.parent
STATIC_ITEMS = ["index.html", "css", "js", "assets"]
IMPORT_RE = re.compile(r"""((?:from\s+|import\s*\(\s*)["'])(\.{1,2}/[^"'?]+\.js)(["'])""")


def static_hash() -> str:
    digest = hashlib.sha256()
    for item in STATIC_ITEMS:
        path = DASHBOARD / item
        files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for f in files:
            digest.update(f.relative_to(DASHBOARD).as_posix().encode())
            digest.update(f.read_bytes())
    return digest.hexdigest()[:10]


def build(out: Path, data_dir: Path) -> dict:
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"{manifest_path} not found: run generate_dashboard_data.py first (or omit --no-generate).")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = f"{manifest['dataset_version'][:8]}-{static_hash()}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for item in STATIC_ITEMS:
        src = DASHBOARD / item
        if src.is_dir():
            shutil.copytree(src, out / item)
        else:
            shutil.copy2(src, out / item)
    (out / "data").mkdir()
    for f in sorted(data_dir.glob("*.json")):
        shutil.copy2(f, out / "data" / f.name)
    missing = [name for name in ["manifest.json", *[m["path"] for m in manifest["files"].values()]]
               if not (out / "data" / name).exists()]
    if missing:
        raise SystemExit(f"Data files listed in the manifest are missing: {missing}")
    index = out / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace("__BUILD_VERSION__", version), encoding="utf-8")
    for js in (out / "js").rglob("*.js"):
        text = js.read_text(encoding="utf-8")
        js.write_text(IMPORT_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={version}{m.group(3)}", text), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "build.json").write_text(json.dumps({"version": version, "dataset_version": manifest["dataset_version"],
                                                "commit": manifest.get("commit", {}).get("sha"),
                                                "generated_at": manifest["generated_at"]}, indent=2), encoding="utf-8")
    return {"version": version, "files": sum(1 for p in out.rglob("*") if p.is_file())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DASHBOARD / "_site", help="output directory (default: %(default)s)")
    parser.add_argument("--data", type=Path, default=DASHBOARD / "data", help="generated data directory")
    parser.add_argument("--no-generate", action="store_true", help="use the existing data instead of regenerating it")
    parser.add_argument("--branch", default=None, help="branch recorded in the dataset manifest")
    args, rest = parser.parse_known_args(argv)
    if not args.no_generate:
        sys.path.insert(0, str(SCRIPT_DIR))
        from generate_dashboard_data import main as generate_main  # noqa: E402
        gen_args = ["--out", str(args.data)] + (["--branch", args.branch] if args.branch else []) + rest
        status = generate_main(gen_args)
        if status:
            return status
    info = build(args.out.resolve(), args.data.resolve())
    print(f"Built site in {args.out} ({info['files']} files, asset version {info['version']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
