"""Repository collections and file inventory.

``dashboard/config/collections.toml`` declares which directories the dashboards
read and with which adapter:

``narrations``        documentary narration records (parsed recursively);
``profiles``          narrator profiles (criticism evidence), one file per narrator ID;
``annotation-table``  a supplementary list (Markdown table keyed by Narration ID);
``reference``         material that is kept in the repository but not machine-read.

Every file in the repository is accounted for: it is either read by an adapter,
recognised as documentation, or reported (unsupported format, directory not
configured).  Nothing is silently ignored and nothing outside the configured
collections can change a count.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ADAPTERS = ("narrations", "profiles", "annotation-table", "reference")
SKIP_TOP = {".git", ".github", "dashboard", "_site", "node_modules", "__pycache__", ".claude"}
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ""}
FORMAT_NAMES = {
    ".pdf": "PDF document", ".docx": "Word document", ".doc": "Word document", ".xlsx": "spreadsheet",
    ".xls": "spreadsheet", ".csv": "CSV table", ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".gif": "image", ".webp": "image", ".zip": "archive", ".json": "JSON file", ".html": "HTML file",
    ".toml": "TOML file", ".yml": "YAML file", ".yaml": "YAML file",
}


@dataclass
class CollectionSpec:
    id: str
    path: str
    adapter: str
    label: str = ""
    annotation_type: str | None = None
    note: str = ""
    configured: bool = True            # False for built-in defaults


@dataclass
class InventoryFile:
    path: str
    collection: str | None
    status: str                        # read | documentation | empty | unsupported | not-read | not-configured
    detail: str = ""


@dataclass
class Inventory:
    collections: list[CollectionSpec]
    files: list[InventoryFile] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)

    def by_adapter(self, adapter: str) -> list[CollectionSpec]:
        return [c for c in self.collections if c.adapter == adapter]


def load_collections(data: dict | None, repo_root: Path, narrations_dir: Path) -> tuple[list[CollectionSpec], list[dict]]:
    """Collections from ``collections.toml`` (or conservative defaults when absent)."""
    issues: list[dict] = []
    specs: list[CollectionSpec] = []
    try:
        narr_rel = narrations_dir.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        narr_rel = narrations_dir.name
    seen_ids, seen_paths = set(), set()
    for idx, raw in enumerate((data or {}).get("collection") or []):
        if not isinstance(raw, dict):
            continue
        cid = str(raw.get("id") or "").strip()
        path = str(raw.get("path") or "").strip().strip("/")
        adapter = str(raw.get("adapter") or "").strip().lower()
        label = f"Collection #{idx + 1} ({cid or path or 'unnamed'})"
        if not cid or not path or adapter not in ADAPTERS:
            issues.append({"code": "collection-malformed", "severity": "error",
                           "path": "dashboard/config/collections.toml",
                           "message": f"{label} needs an 'id', a 'path' and an 'adapter' ({', '.join(ADAPTERS)})."})
            continue
        if cid in seen_ids or path in seen_paths:
            issues.append({"code": "collection-duplicate", "severity": "error",
                           "path": "dashboard/config/collections.toml",
                           "message": f"{label}: the id or path is configured twice."})
            continue
        if adapter == "annotation-table" and not str(raw.get("annotation_type") or "").strip():
            issues.append({"code": "collection-malformed", "severity": "error",
                           "path": "dashboard/config/collections.toml",
                           "message": f"{label}: an annotation-table collection needs an 'annotation_type'."})
            continue
        seen_ids.add(cid)
        seen_paths.add(path)
        specs.append(CollectionSpec(id=cid, path=path, adapter=adapter, label=str(raw.get("label") or cid).strip(),
                                    annotation_type=(str(raw.get("annotation_type") or "").strip() or None),
                                    note=str(raw.get("note") or "").strip()))
    # The narrations directory passed to the generator is always the documentary collection.
    narr = [s for s in specs if s.adapter == "narrations"]
    if not narr:
        specs.insert(0, CollectionSpec(id="narrations", path=narr_rel, adapter="narrations",
                                       label="Narration records", configured=False))
    elif narr[0].path != narr_rel:
        narr[0].path = narr_rel
    if not any(s.adapter == "profiles" for s in specs) and (repo_root / "narrators").is_dir():
        specs.append(CollectionSpec(id="narrators", path="narrators", adapter="profiles",
                                    label="Narrator profiles", configured=False))
    for spec in specs:
        if spec.configured and not (repo_root / spec.path).is_dir():
            issues.append({"code": "collection-missing-directory", "severity": "warning",
                           "path": "dashboard/config/collections.toml",
                           "message": f"Collection '{spec.id}' points at '{spec.path}/', which does not exist."})
    return specs, issues


def collection_files(repo_root: Path, spec: CollectionSpec) -> list[Path]:
    """Every file below a collection directory, in stable order (hidden files skipped)."""
    base = repo_root / spec.path
    if not base.is_dir():
        return []
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if not name.startswith("."):
                out.append(Path(dirpath) / name)
    return out


def describe_format(path: Path) -> str:
    suffix = path.suffix.lower()
    return FORMAT_NAMES.get(suffix, f"'{suffix or 'no extension'}' file")


def build_inventory(repo_root: Path, specs: list[CollectionSpec], read_status: dict[str, tuple[str, str]]) -> Inventory:
    """Account for every repository file.

    ``read_status`` maps a repository-relative path to ``(status, detail)`` as
    reported by the adapter that handled it.
    """
    inv = Inventory(collections=specs)
    spec_by_path = sorted(specs, key=lambda s: -len(s.path))
    root = repo_root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).resolve().relative_to(root)
        if rel_dir == Path("."):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_TOP and not d.startswith("."))
        else:
            dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d != "__pycache__")
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            rel = (rel_dir / name).as_posix() if rel_dir != Path(".") else name
            spec = next((s for s in spec_by_path if rel == s.path or rel.startswith(s.path + "/")), None)
            path = Path(dirpath) / name
            if rel in read_status:
                status, detail = read_status[rel]
                inv.files.append(InventoryFile(rel, spec.id if spec else None, status, detail))
            elif spec is None:
                if rel_dir == Path("."):
                    inv.files.append(InventoryFile(rel, None, "documentation", "repository-level file (not data)"))
                else:
                    inv.files.append(InventoryFile(rel, None, "not-configured",
                                                   f"directory '{rel.split('/')[0]}/' is not listed in "
                                                   "dashboard/config/collections.toml, so this file is not read"))
            elif spec.adapter == "reference":
                if name.lower() == "readme.md":
                    inv.files.append(InventoryFile(rel, spec.id, "documentation", "collection description"))
                else:
                    inv.files.append(InventoryFile(rel, spec.id, "not-read",
                                                   f"{describe_format(path)} kept for reference; not machine-read"
                                                   + (f" ({spec.note})" if spec.note else "")))
            elif path.suffix.lower() not in TEXT_SUFFIXES:
                inv.files.append(InventoryFile(rel, spec.id, "unsupported",
                                               f"{describe_format(path)}: this format is not supported by the "
                                               f"'{spec.adapter}' adapter"))
            else:
                inv.files.append(InventoryFile(rel, spec.id, "not-read", "not recognised by the collection's adapter"))
    for f in inv.files:
        if f.status == "unsupported":
            inv.issues.append({"code": "unsupported-format", "severity": "warning", "category": "needs-review",
                               "path": f.path, "message": f"{f.path}: {f.detail}."})
        elif f.status == "not-configured":
            inv.issues.append({"code": "directory-not-configured", "severity": "info", "category": "needs-review",
                               "path": f.path, "message": f"{f.path}: {f.detail}."})
    return inv
