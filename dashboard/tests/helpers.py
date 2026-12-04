"""Shared helpers: build temporary narration collections for tests.

Tests never touch the real narrations/ directory except for read-only checks.
"""

from __future__ import annotations

import sys
import tempfile
import textwrap
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from isnad_dashboard.output import validate  # noqa: E402
from isnad_dashboard.pipeline import generate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def record_text(nid: str, flows: list[str], compiler: str = "Test Compiler al-Mujarrib",
                compilation: str | None = None, chain_lists: list[list[str]] | None = None,
                arabic_flows: list[str] | None = None, flow_notes: list[str] | None = None,
                route_labels: bool | None = None, hadith_number: str | None = None) -> str:
    """Markdown in the repository's standard narration format."""
    route_labels = len(flows) > 1 if route_labels is None else route_labels
    lines = [f"# Test Narration {nid}", "", f"**Narration ID:** {nid}", "", "## Isnad", "",
             "### Arabic Isnad", "", "حدثنا", "", "### Isnad Flow", ""]
    for note in flow_notes or []:
        lines += [note, ""]
    for i, flow in enumerate(flows, 1):
        lines += [f"**English — Route {i}:**" if route_labels else "**English:**", "", flow, ""]
    for i, flow in enumerate(arabic_flows or [], 1):
        lines += [f"**Arabic — Route {i}:**" if route_labels else "**Arabic:**", "", flow, ""]
    if chain_lists:
        lines += ["### Chain of Transmission", ""]
        for i, entries in enumerate(chain_lists, 1):
            if len(chain_lists) > 1:
                lines += [f"**Route {i}:**", ""]
            lines += [f"{n}. {e}" for n, e in enumerate(entries, 1)] + [""]
    lines += ["## Matn", "", "### English Matn", "", "Text.", "", "## Full Reference", "",
              f"- **Compiler:** {compiler}", f"- **Compilation:** {compilation or 'Book ' + nid.split('-')[0]}"]
    if hadith_number:
        lines.append(f"- **Hadith number:** {hadith_number}")
    return "\n".join(lines) + "\n"


class Collection:
    """A temporary repository with a narrations/ directory."""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.narrations = self.root / "narrations"
        self.narrations.mkdir()
        self.config = self.root / "dashboard" / "config"
        self.config.mkdir(parents=True)

    def add(self, folder: str, nid: str, text: str, filename: str | None = None) -> Path:
        path = self.narrations / folder / (filename or f"{nid}.md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def add_record(self, folder: str, nid: str, flows: list[str], **kwargs) -> Path:
        return self.add(folder, nid, record_text(nid, flows, **kwargs))

    def readme(self, folder: str, title: str, prefix: str | None = None) -> None:
        path = self.narrations / folder / "README.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        body = f"# {title}\n\n" + (f"- **Narration prefix:** {prefix}\n" if prefix else "")
        path.write_text(body, encoding="utf-8")

    def register(self, toml: str) -> None:
        (self.config / "narrator_identities.toml").write_text(textwrap.dedent(toml), encoding="utf-8")

    def tabaqat(self, toml: str) -> None:
        (self.config / "tabaqat.toml").write_text(textwrap.dedent(toml), encoding="utf-8")

    def collections(self, toml: str) -> None:
        (self.config / "collections.toml").write_text(textwrap.dedent(toml), encoding="utf-8")

    def write(self, relative: str, text: str | bytes) -> Path:
        """Any other file of the temporary repository (a profile, a supplementary list, …)."""
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")
        return path

    def remove(self, relative: str) -> None:
        (self.root / relative).unlink()

    def generate(self) -> dict:
        """The datasets without the validation step (for tests of what validation refuses)."""
        return generate(self.narrations, self.root, self.config, commit={"sha": None}, slug="example/repo",
                        generated_at="2000-01-01T00:00:00Z", include_history=False)

    def problems(self) -> list[str]:
        """Validation errors of the current state: a non-empty list means nothing would be published."""
        return validate(self.generate())

    def build(self) -> dict:
        datasets = self.generate()
        errors = validate(datasets)
        if errors:
            raise AssertionError("internal validation failed: " + "; ".join(errors[:5]))
        return datasets

    def cleanup(self) -> None:
        self._tmp.cleanup()


def summary(datasets: dict, standard: str = "confirmed") -> dict:
    return datasets["summary.json"][standard]


# Distinctive (fully specific) narrator names used by the fixtures.
A = "Ḥabīb ibn Thābit al-Asadī"
B = "ʿAṭāʾ ibn Yasār al-Hilālī"
C = "Sālim ibn ʿAbd Allāh al-ʿUmarī"
D = "Qays ibn Abī Ḥāzim al-Bajalī"
E = "Nāfiʿ ibn Sarjis al-Daylamī"
F = "Masrūq ibn al-Ajdaʿ al-Hamdānī"
G = "Shaqīq ibn Salama al-Asadī"
H = "Zirr ibn Ḥubaysh al-Asadī"


def chain(*names: str) -> str:
    return " → ".join(names)
