"""Discovery of narration files and source (hadith book) metadata.

Only the ``narrations/`` directory is scanned.  README files inside it are read
as folder/source metadata and are never counted as narrations.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .markdown import extract_fields, first_heading, parse_sections
from .records import NarrationRecord, parse_record
from .text import collapse_ws, contains_arabic, loose_key, nfc, strip_markdown

NARRATION_SUFFIXES = {".md", ".markdown", ""}
README_RE = re.compile(r"^readme(\.[a-z0-9]+)?$", re.IGNORECASE)


@dataclass
class FolderMeta:
    folder: str                     # relative to narrations/
    path: str                       # repository-relative README path
    title: str | None
    fields: dict[str, str]
    prefix: str | None


@dataclass
class Source:
    source_id: str
    title: str
    arabic_title: str | None
    compiler: str | None
    prefixes: list[str]
    folders: list[str]
    readme: str | None
    title_variants: list[str] = field(default_factory=list)
    basis: str = ""


@dataclass
class DiscoveryResult:
    records: list[NarrationRecord]
    folders: dict[str, FolderMeta]
    skipped: list[dict]             # files that were not parsed as narrations
    issues: list[dict]              # repository-level issues
    files_discovered: int


def _rel(path: Path, base: Path) -> str:
    return path.relative_to(base).as_posix()


def read_folder_meta(path: Path, narrations_dir: Path, repo_root: Path) -> FolderMeta:
    text = nfc(path.read_text(encoding="utf-8", errors="replace"))
    root = parse_sections(text)
    fields_list = []
    for sec in root.walk():
        fields_list.extend(extract_fields(sec.lines))
    fields = {}
    for key, value, _ in fields_list:
        fields.setdefault(key.lower(), value)
    title = first_heading(root)
    if not title:
        for line in text.splitlines():
            if line.strip():
                title = strip_markdown(line)
                break
    prefix = fields.get("narration prefix")
    if prefix:
        prefix = re.sub(r"[^A-Za-z]", "", prefix).upper() or None
    return FolderMeta(folder=_rel(path.parent, narrations_dir), path=_rel(path, repo_root),
                      title=title, fields=fields, prefix=prefix)


def discover(narrations_dir: Path, repo_root: Path) -> DiscoveryResult:
    narrations_dir = narrations_dir.resolve()
    repo_root = repo_root.resolve()
    records: list[NarrationRecord] = []
    folders: dict[str, FolderMeta] = {}
    skipped: list[dict] = []
    issues: list[dict] = []
    files_discovered = 0
    if not narrations_dir.is_dir():
        raise FileNotFoundError(f"narrations directory not found: {narrations_dir}")

    for dirpath, dirnames, filenames in os.walk(narrations_dir, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        current = Path(dirpath)
        for name in sorted(filenames):
            path = current / name
            rel_repo = _rel(path, repo_root)
            if name.startswith("."):
                continue
            files_discovered += 1
            if path.is_symlink():
                skipped.append({"path": rel_repo, "reason": "symbolic link (not followed)"})
                continue
            if README_RE.match(name):
                meta = read_folder_meta(path, narrations_dir, repo_root)
                folders[meta.folder] = meta
                continue
            suffix = path.suffix.lower()
            if suffix not in NARRATION_SUFFIXES or (suffix == "" and "." in name.strip(".")):
                skipped.append({"path": rel_repo, "reason": f"unsupported file type '{suffix or name}'"})
                continue
            try:
                raw = path.read_bytes()
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                skipped.append({"path": rel_repo, "reason": "not valid UTF-8 text"})
                continue
            if not text.strip():
                skipped.append({"path": rel_repo, "reason": "empty file"})
                continue
            folder = _rel(current, narrations_dir)
            stem = name[: -len(path.suffix)] if path.suffix else name
            try:
                record = parse_record(text, rel_repo, "" if folder == "." else folder, stem)
            except Exception as exc:  # pragma: no cover - defensive: never abort the whole build
                skipped.append({"path": rel_repo, "reason": f"parser error: {exc.__class__.__name__}: {exc}"})
                continue
            if suffix == "":
                record.issues.append({"code": "missing-extension", "severity": "info",
                                      "message": "File has no .md extension (parsed as Markdown).", "line": None})
            records.append(record)
    records.sort(key=lambda r: r.path)
    return DiscoveryResult(records=records, folders=folders, skipped=skipped, issues=issues,
                           files_discovered=files_discovered)


def _clean_title(value: str | None) -> str | None:
    if not value:
        return None
    value = strip_markdown(value)
    value = re.sub(r"\([^()]*[؀-ۿ][^()]*\)", "", value)
    value = re.sub(r"\s+—\s+.*$", "", value) if " — " in value and not contains_arabic(value.split(" — ")[0]) else value
    value = collapse_ws(value).strip(" ,;:.")
    return value or None


def _arabic_part(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(r"[؀-ۿ][؀-ۿ\s]*", value)
    return collapse_ws(match.group(0)) if match else None


def resolve_sources(records: list[NarrationRecord], folders: dict[str, FolderMeta],
                    config: dict) -> tuple[dict[str, Source], dict[str, str], list[dict]]:
    """Assign every record to a source (hadith book).

    The source identifier is the narration-ID prefix (e.g. ``MUS``), which each
    folder README documents as the "Narration prefix".  Folder names are used only
    when a record has no recognisable prefix.  ``config['sources']`` may merge
    prefixes or override titles (documented mappings).
    """
    issues: list[dict] = []
    alias_map = {k.upper(): v.upper() for k, v in (config.get("prefix_aliases") or {}).items()}
    overrides = {k.upper(): v for k, v in (config.get("source") or {}).items()} if isinstance(config.get("source"), dict) else {}
    prefix_readme = {}
    for meta in folders.values():
        if meta.prefix:
            prefix_readme.setdefault(meta.prefix, meta)

    record_source: dict[str, str] = {}
    members: dict[str, list[NarrationRecord]] = {}
    for rec in records:
        if rec.id_prefix:
            sid = alias_map.get(rec.id_prefix, rec.id_prefix)
        else:
            sid = "FOLDER:" + (rec.folder or ".")
            issues.append({"code": "source-from-folder", "severity": "warning", "path": rec.path,
                           "narration_id": rec.narration_id,
                           "message": "No narration-ID prefix; the folder is used as the source identifier."})
        record_source[rec.path] = sid
        members.setdefault(sid, []).append(rec)

    sources: dict[str, Source] = {}
    for sid, recs in sorted(members.items()):
        titles = Counter()
        compilers = Counter()
        arabic_titles = Counter()
        for rec in recs:
            t = _clean_title(rec.fields.get("compilation") or rec.fields.get("collection"))
            if t:
                titles[t] += 1
            a = rec.fields.get("arabic compilation title") or rec.fields.get("arabic title") or _arabic_part(rec.fields.get("compilation") or rec.fields.get("collection"))
            if a:
                arabic_titles[collapse_ws(a)] += 1
            c = _clean_title(rec.fields.get("compiler"))
            if c:
                compilers[c] += 1
        folders_used = sorted({r.folder for r in recs})
        readme = prefix_readme.get(sid)
        if readme is None and len(folders_used) == 1 and folders_used[0] in folders:
            readme = folders[folders_used[0]]
        override = overrides.get(sid, {}) if isinstance(overrides.get(sid, {}), dict) else {}
        basis = "narration-ID prefix"
        if override.get("title"):
            title, basis = override["title"], "dashboard/config/sources.toml"
        elif titles:
            title = titles.most_common(1)[0][0]
        elif readme and readme.title:
            title = _clean_title(readme.title) or sid
        else:
            title = folders_used[0] if folders_used else sid
        compiler = override.get("compiler") or (compilers.most_common(1)[0][0] if compilers else None)
        if not compiler and readme:
            compiler = _clean_title(readme.fields.get("compiler") or readme.fields.get("author"))
        arabic_title = override.get("arabic_title") or (arabic_titles.most_common(1)[0][0] if arabic_titles else None)
        if not arabic_title and readme:
            arabic_title = readme.fields.get("arabic title")
        variants = sorted({t for t in titles if loose_key(t) != loose_key(title)})
        if variants and not override.get("title"):
            issues.append({"code": "source-title-variants", "severity": "info", "source_id": sid,
                           "message": f"Records with prefix {sid} give different compilation titles: "
                                      + "; ".join([title] + variants)})
        if len(folders_used) > 1:
            issues.append({"code": "source-in-multiple-folders", "severity": "info", "source_id": sid,
                           "message": f"Source {sid} has records in several folders: " + ", ".join(folders_used)})
        sources[sid] = Source(source_id=sid, title=title, arabic_title=arabic_title, compiler=compiler,
                              prefixes=sorted({r.id_prefix for r in recs if r.id_prefix}),
                              folders=folders_used, readme=readme.path if readme else None,
                              title_variants=variants, basis=basis)

    # Different prefixes that share the same title may be aliases of one book.
    by_title: dict[str, list[str]] = {}
    for sid, src in sources.items():
        by_title.setdefault(loose_key(src.title), []).append(sid)
    for key, sids in by_title.items():
        if len(sids) < 2:
            continue
        compilers = [loose_key(sources[s].compiler or "") for s in sids]
        if all(compilers) and len(set(compilers)) == len(compilers):
            issues.append({"code": "shared-title-different-compilers", "severity": "info", "source_id": ",".join(sids),
                           "message": f"Sources {', '.join(sids)} share the title '{sources[sids[0]].title}' but have "
                                      "different compilers; they are kept as separate books and displayed with the compiler's name."})
        else:
            issues.append({"code": "possible-source-alias", "severity": "warning", "source_id": ",".join(sids),
                           "message": f"Sources {', '.join(sids)} share the title '{sources[sids[0]].title}'. "
                                      "If they are the same book, map them in dashboard/config/sources.toml (prefix_aliases)."})
    # Folders with README but no narrations (documented, not an error).
    used = {r.folder for r in records}
    for folder, meta in sorted(folders.items()):
        if folder not in used and not any(u.startswith(folder + "/") for u in used if folder != "."):
            issues.append({"code": "empty-source-folder", "severity": "info", "path": meta.path,
                           "message": f"Folder '{folder}' has a README but no narration files yet."})
    return sources, record_source, issues
