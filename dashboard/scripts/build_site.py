#!/usr/bin/env python3
"""Assemble the static dashboard website (for GitHub Pages or any static host).

    python dashboard/scripts/build_site.py            # regenerate data, then build dashboard/_site
    python dashboard/scripts/build_site.py --no-generate --out /tmp/site

One build holds both entry points: the isnād dashboard at the root of the site
and the Ṭabaqāt dashboard in ``tabaqat/``.  They share the data directory, the
base stylesheet and the utility module, and refer to each other and to those
files by relative paths only, so the site works under any path prefix.

Every JavaScript/CSS reference receives a ``?v=<version>`` suffix derived from
the dataset and the static files, so browsers always fetch the files that
belong to the deployed dataset (the data files themselves are versioned by
their content hash through manifest.json).  The build fails if a page or a
module refers to a local file that is not part of the site.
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
STATIC_ITEMS = ["index.html", "css", "js", "assets", "tabaqat"]
ENTRY_POINTS = ["index.html", "tabaqat/index.html"]
IMPORT_RE = re.compile(r"""((?:from\s+|import\s*\(\s*)["'])(\.{1,2}/[^"'?]+\.js)(["'])""")
VERSIONED_IMPORT_RE = re.compile(r"""(?:from\s+|import\s*\(\s*)["'](\.{1,2}/[^"'?]+\.js)(?:\?[^"']*)?["']""")
HTML_REF_RE = re.compile(r"""(?:href|src)=["']([^"'#?]+)(?:\?[^"']*)?(?:#[^"']*)?["']""")


def static_hash() -> str:
    digest = hashlib.sha256()
    for item in STATIC_ITEMS:
        path = DASHBOARD / item
        files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for f in files:
            digest.update(f.relative_to(DASHBOARD).as_posix().encode())
            digest.update(f.read_bytes())
    return digest.hexdigest()[:10]


def check_references(out: Path) -> list[str]:
    """Local files that a page or a module of the built site refers to but that do not exist.

    Both entry points must be present, and no reference may leave the site: the nested
    dashboard reaches the shared files with ``../``, which only works if nothing climbs
    above the site root.
    """
    problems: list[str] = []
    root = out.resolve()

    def target(base: Path, ref: str) -> Path | None:
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", ref) or ref.startswith("//"):
            return None  # another site
        if ref.startswith("/"):
            problems.append(f"{base.relative_to(root).as_posix()}: absolute path {ref!r} breaks under a path prefix")
            return None
        return (base.parent / ref).resolve()

    def check(base: Path, ref: str) -> None:
        path = target(base, ref)
        if path is None:
            return
        where = base.relative_to(root).as_posix()
        if root != path and root not in path.parents:
            problems.append(f"{where}: {ref!r} points outside the site")
        elif path.is_dir():
            if not (path / "index.html").is_file():
                problems.append(f"{where}: {ref!r} is a folder without an index.html")
        elif not path.is_file():
            problems.append(f"{where}: {ref!r} does not exist")

    for entry in ENTRY_POINTS:
        if not (root / entry).is_file():
            problems.append(f"entry point {entry} is missing")
    for page in sorted(root.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        if "__BUILD_VERSION__" in text:
            problems.append(f"{page.relative_to(root).as_posix()}: unreplaced build version placeholder")
        for ref in HTML_REF_RE.findall(text):
            check(page, ref)
    for js in sorted(root.rglob("*.js")):
        for ref in VERSIONED_IMPORT_RE.findall(js.read_text(encoding="utf-8")):
            check(js, ref)
    return problems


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
    for page in sorted(out.rglob("*.html")):
        page.write_text(page.read_text(encoding="utf-8").replace("__BUILD_VERSION__", version), encoding="utf-8")
    for js in sorted(out.rglob("*.js")):
        text = js.read_text(encoding="utf-8")
        js.write_text(IMPORT_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={version}{m.group(3)}", text), encoding="utf-8")
    broken = check_references(out)
    if broken:
        raise SystemExit("The built site refers to files that are not part of it:\n  " + "\n  ".join(broken))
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
    sys.path.insert(0, str(SCRIPT_DIR))
    from isnad_dashboard.output import tolerant_console  # noqa: E402
    tolerant_console()
    if not args.no_generate:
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
