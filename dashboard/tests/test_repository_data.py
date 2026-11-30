"""Read-only checks against the real narrations/ directory.

These tests validate the generated statistics against independent, simple
scans of the original files.  They never modify narration data.
"""

import json
import re
import unittest
from pathlib import Path

from helpers import REPO_ROOT, generate, validate

NARRATIONS = REPO_ROOT / "narrations"
ARABIC = re.compile(r"[؀-ۿ]")


def independent_narration_files() -> list[str]:
    out = []
    for path in sorted(NARRATIONS.rglob("*")):
        if path.is_file() and not path.name.lower().startswith("readme") and not path.name.startswith("."):
            if path.suffix.lower() in {".md", ".markdown", ""}:
                out.append(path.relative_to(REPO_ROOT).as_posix())
    return out


def independent_flow_lines() -> int:
    """English chain lines inside Isnad Flow sections (a simple, separate scan)."""
    total = 0
    for rel in independent_narration_files():
        in_flow = False
        for line in (REPO_ROOT / rel).read_text(encoding="utf-8").splitlines():
            if re.match(r"^#{1,6} ", line):
                in_flow = "flow" in line.lower()
                continue
            if not in_flow or ("→" not in line and "←" not in line):
                continue
            body = re.sub(r"^\s*\*\*(English|Arabic)[^*]*\*\*\s*", "", line).replace("**", "")
            if body.strip().lower().startswith("direction"):
                continue
            arabic_letters = len(ARABIC.findall(body))
            latin_letters = len(re.findall(r"[A-Za-z]", body))
            if latin_letters >= arabic_letters:
                total += 1
    return total


@unittest.skipUnless(NARRATIONS.is_dir(), "repository narrations/ directory not available")
class TestRepositoryData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = generate(NARRATIONS, REPO_ROOT, REPO_ROOT / "dashboard" / "config",
                            generated_at="2000-01-01T00:00:00Z", include_history=False)

    def test_internal_consistency(self):
        self.assertEqual(validate(self.data), [])

    def test_every_narration_file_is_accounted_for(self):
        files = independent_narration_files()
        occ_paths = {o["path"] for o in self.data["occurrences.json"]["occurrences"]}
        source_records = {r for s in self.data["sources.json"]["sources"] for r in s["records"]}
        self.assertEqual(self.data["manifest.json"]["counts"]["narration_files"], len(files))
        self.assertEqual(self.data["summary.json"]["confirmed"]["narrations"], len(files))
        self.assertEqual(len(source_records), len(files))
        self.assertTrue(occ_paths <= set(files))
        self.assertTrue(all(p.startswith("narrations/") for p in occ_paths))

    def test_no_data_from_other_directories(self):
        for o in self.data["occurrences.json"]["occurrences"]:
            self.assertTrue(o["path"].startswith("narrations/"), o["path"])
        self.assertNotIn("N000009-muhammad-ibn-amr", json.dumps(self.data["occurrences.json"]))

    def test_flow_statement_count_matches_independent_scan(self):
        statements = {o["narration_id"] + "/" + o["route"].rstrip("abcdefghijklmnopqrstuvwxyz")
                      for o in self.data["occurrences.json"]["occurrences"]}
        self.assertEqual(len(statements), independent_flow_lines())

    def test_transmission_order_is_preserved(self):
        for o in self.data["occurrences.json"]["occurrences"]:
            if o["branch"]:
                continue   # coupled narrators: checked in the unit tests
            # Every name must be found in the recorded line *after* the previous one.
            cursor = 0
            for m in o["m"]:
                idx = o["english"].find(m["n"], cursor)
                self.assertGreaterEqual(idx, 0, f"{o['id']}: {m['n']!r} missing or out of order")
                cursor = idx + len(m["n"])

    def test_arabic_text_is_preserved(self):
        arabic = [m["ar"] for o in self.data["occurrences.json"]["occurrences"] for m in o["m"] if m["ar"]]
        self.assertGreater(len(arabic), 500)
        for text in arabic:
            self.assertTrue(ARABIC.search(text), text)
            self.assertNotIn("�", text)

    def test_identity_merges_are_documented(self):
        for ident in self.data["narrators.json"]["identities"]:
            if ident["kind"] == "shared" and len(ident["forms"]) > 1 and len({f["form"] for f in ident["forms"] if f["count"]}) > 1:
                self.assertTrue(ident["evidence"] or ident["status"].startswith("confirmed (single"),
                                f"{ident['display']} merges several forms without evidence")

    def test_graph_edges_come_from_recorded_chains(self):
        recorded = set()
        for o in self.data["occurrences.json"]["occurrences"]:
            if not o["counted"]:
                continue
            for a, b, link in zip(o["m"], o["m"][1:], o["links"]):
                recorded.add((a["c"], b["c"]))
        for a, b, *_ in self.data["stats.json"]["confirmed"]["top_edges"]:
            self.assertIn((a, b), recorded)

    def test_output_is_deterministic(self):
        again = generate(NARRATIONS, REPO_ROOT, REPO_ROOT / "dashboard" / "config",
                         generated_at="2000-01-01T00:00:00Z", include_history=False)
        for name in ("summary.json", "chains.json", "occurrences.json", "narrators.json", "sources.json"):
            self.assertEqual(json.dumps(self.data[name], sort_keys=True, ensure_ascii=False),
                             json.dumps(again[name], sort_keys=True, ensure_ascii=False), name)

    def test_narration_data_is_not_modified(self):
        # The generator must be read-only with respect to narrations/.
        before = {p: p.stat().st_mtime_ns for p in NARRATIONS.rglob("*") if p.is_file()}
        generate(NARRATIONS, REPO_ROOT, REPO_ROOT / "dashboard" / "config", include_history=False)
        after = {p: p.stat().st_mtime_ns for p in NARRATIONS.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
