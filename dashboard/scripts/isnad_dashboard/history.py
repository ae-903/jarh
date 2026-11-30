"""Git metadata (commit, timestamp) and collection growth from repository history.

Everything here is optional: when git or the history is unavailable (for
example a shallow clone), the dashboard simply omits the growth chart.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

README_RE = re.compile(r"(^|/)readme(\.[a-z0-9]+)?$", re.IGNORECASE)


def _git(repo_root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True, text=True,
                             timeout=60, check=True)
        return out.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def _is_narration_path(path: str) -> bool:
    if not path.startswith("narrations/"):
        return False
    name = path.rsplit("/", 1)[-1]
    if name.startswith(".") or README_RE.search(path):
        return False
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return suffix in {"md", "markdown", ""}


def commit_info(repo_root: Path) -> dict:
    sha = os.environ.get("GITHUB_SHA") or (_git(repo_root, "rev-parse", "HEAD") or "").strip() or None
    date = None
    subject = None
    if sha:
        out = _git(repo_root, "show", "-s", "--format=%cI%x1f%s", sha)
        if out and "\x1f" in out:
            date, subject = out.strip().split("\x1f", 1)
    return {"sha": sha, "short": sha[:7] if sha else None, "date": date, "subject": subject}


def repository_slug(repo_root: Path) -> str | None:
    """owner/name from GITHUB_REPOSITORY or the origin remote (credentials are never kept)."""
    slug = os.environ.get("GITHUB_REPOSITORY")
    if slug:
        return slug
    url = (_git(repo_root, "remote", "get-url", "origin") or "").strip()
    match = re.search(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url) or \
        re.search(r"/git/([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    return None


def growth(repo_root: Path) -> dict:
    """Number of narration files in narrations/ after each commit that touched it."""
    shallow = (_git(repo_root, "rev-parse", "--is-shallow-repository") or "").strip()
    out = _git(repo_root, "log", "--reverse", "--no-renames", "--name-status",
               "--format=@@%H%x1f%cI", "--", "narrations")
    if out is None:
        return {"available": False, "reason": "git history is not available", "points": []}
    files: set[str] = set()
    points = []
    current = None
    for line in out.splitlines():
        if line.startswith("@@"):
            if current:
                points.append({**current, "files": len(files)})
            sha, date = line[2:].split("\x1f", 1)
            current = {"sha": sha[:7], "date": date}
            continue
        if not line.strip() or current is None:
            continue
        parts = line.split("\t")
        status, paths = parts[0], parts[1:]
        if not paths:
            continue
        path = paths[-1]
        if not _is_narration_path(path):
            continue
        if status.startswith("D"):
            files.discard(path)
        else:
            files.add(path)
    if current:
        points.append({**current, "files": len(files)})
    result = {"available": bool(points), "points": points, "shallow": shallow == "true"}
    if shallow == "true":
        result["reason"] = "the build used a shallow clone, so early history may be missing"
    if not points:
        result["reason"] = "no commits touching narrations/ were found"
    return result
