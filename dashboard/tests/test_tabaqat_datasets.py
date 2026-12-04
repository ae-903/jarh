"""The generated Ṭabaqāt datasets: deterministic, regenerated from the inputs, validated before use."""

import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import validate
from isnad_dashboard.output import dumps, write_datasets
from tabaqat_fixtures import (AISHA, ALI, AMASH, ASWAD, HISHAM, IBRAHIM, IDS, MUAWIYA, MUSLIM, URWA, YAHYA, ZUHRI,
                              assertion, base_register, chain, collection, identity, narrator, route, tab)

import generate_dashboard_data  # the command-line entry point (dashboard/scripts is on the path via helpers)

VIA_HISHAM = chain(MUSLIM, YAHYA, MUAWIYA, HISHAM, URWA, AISHA)
VIA_AMASH = chain(MUSLIM, YAHYA, MUAWIYA, AMASH, IBRAHIM, ASWAD, AISHA)
TABAQAT_FILES = ("tabaqat.json", "tabaqat_review.json", "tabaqat_profiles.json")
BREAK = ("# List\n\n| Narration ID | Where the break is | Evidence |\n|---|---|---|\n"
         "| [BKA-1](https://example.org/BKA-1.md) | Hishām ibn ʿUrwa → ʿUrwa ibn al-Zubayr. | Evidence. |\n")


class DatasetCase(unittest.TestCase):
    def collection(self, **kwargs):
        col = collection(**kwargs)
        self.addCleanup(col.cleanup)
        col.add_record("book-a", "BKA-1", [VIA_HISHAM])
        col.add_record("book-a", "BKA-2", [VIA_AMASH])
        return col

    def written(self, datasets: dict) -> tuple[dict, dict]:
        """(manifest, file bytes) as the build writes them."""
        with tempfile.TemporaryDirectory() as tmp:
            manifest = write_datasets(datasets, Path(tmp))
            return manifest, {p.name: p.read_bytes() for p in sorted(Path(tmp).iterdir())}


class TestDeterminism(DatasetCase):
    def full(self):
        col = self.collection(assertions=assertion(IDS[MUAWIYA], 9, "من كبار التاسعة"))
        col.write("munqati_reports/list.md", BREAK)
        col.write("narrators/N000001-hisham.md", "# Hishām\n\nResearch text.\n")
        col.write("narrators/N000005-abu-muawiya.md", "")
        return col

    def test_the_same_inputs_give_byte_identical_datasets(self):
        col = self.full()
        first, second = self.written(col.build()), self.written(col.build())
        self.assertEqual(first[1], second[1])
        self.assertEqual(first[0]["dataset_version"], second[0]["dataset_version"])
        for name in TABAQAT_FILES:
            self.assertIn(name, first[1])

    def test_only_the_timestamp_depends_on_when_the_build_ran(self):
        col = self.full()
        a = self.written(col.build())
        later = dict(col.build())
        later["manifest.json"] = {**later["manifest.json"], "generated_at": "2031-05-06T07:08:09Z"}
        b = self.written(later)
        self.assertEqual(a[0]["dataset_version"], b[0]["dataset_version"])
        self.assertEqual(a[0]["files"], b[0]["files"])
        self.assertNotEqual(a[1]["manifest.json"], b[1]["manifest.json"])
        for name in TABAQAT_FILES:
            self.assertNotIn(b"2000-01-01", a[1][name], f"{name} must not embed the build time")

    def test_the_order_in_which_files_were_created_does_not_matter(self):
        one = collection()
        self.addCleanup(one.cleanup)
        two = collection()
        self.addCleanup(two.cleanup)
        records = [("BKA-1", VIA_HISHAM), ("BKA-2", VIA_AMASH), ("BKA-3", chain(MUSLIM, ALI, HISHAM, URWA))]
        for nid, flow in records:
            one.add_record("book-a", nid, [flow])
        for nid, flow in reversed(records):
            two.add_record("book-a", nid, [flow])
        for name in TABAQAT_FILES:
            self.assertEqual(dumps(one.build()[name]), dumps(two.build()[name]), name)

    def test_the_manifest_lists_every_dataset_with_its_hash(self):
        manifest, files = self.written(self.full().build())
        self.assertEqual(sorted([f["path"] for f in manifest["files"].values()] + ["manifest.json"]), sorted(files))
        for entry in manifest["files"].values():
            self.assertEqual(entry["bytes"], len(files[entry["path"]]))
            self.assertRegex(entry["hash"], r"^[0-9a-f]{16}$")
        counts = manifest["counts"]
        self.assertEqual((counts["tabaqat_narrators"], counts["tabaqat_assigned"], counts["tabaqat_profiles"],
                          counts["tabaqat_annotations"], counts["tabaqat_unresolved_mentions"]), (9, 1, 2, 1, 0))


class TestRegeneration(DatasetCase):
    """Nothing is cached between builds: every change of an input shows in the next dataset."""

    def version(self, col) -> str:
        return self.written(col.build())[0]["dataset_version"]

    def test_adding_a_record_adds_its_routes_and_people(self):
        col = self.collection()
        before, v0 = tab(col.build())["metrics"], self.version(col)
        col.add_record("book-c", "BKC-1", [chain(MUSLIM, ALI, ZUHRI, URWA, AISHA)])
        after = tab(col.build())["metrics"]
        self.assertEqual((after["records"], after["routes"]), (before["records"] + 1, before["routes"] + 1))
        self.assertEqual(after["narrators"], before["narrators"] + 2, "ʿAlī and al-Zuhrī are new; the others are not")
        self.assertNotEqual(self.version(col), v0)

    def test_editing_a_chain_changes_the_levels_of_that_route_only(self):
        col = self.collection()
        d0 = col.build()
        col.add_record("book-a", "BKA-1", [chain(MUSLIM, YAHYA, ALI, MUAWIYA, HISHAM, URWA, AISHA)])
        d1 = col.build()
        self.assertEqual(narrator(d0, IDS[MUAWIYA])["levels"], [3, 4])
        self.assertEqual(narrator(d1, IDS[MUAWIYA])["levels"], [3, 4])
        self.assertEqual(narrator(d0, IDS[YAHYA])["levels"], [4, 5])
        self.assertEqual(narrator(d1, IDS[YAHYA])["levels"], [5], "Yaḥyā now stands one step further in BKA-1")
        self.assertEqual(route(d0, "BKA-2#r1"), route(d1, "BKA-2#r1"))
        self.assertNotEqual(route(d0, "BKA-1#r1")["key"], route(d1, "BKA-1#r1")["key"], "a different chain, a different key")

    def test_deleting_a_record_removes_its_occurrences(self):
        col = self.collection()
        col.remove("narrations/book-a/BKA-2.md")
        d = col.build()
        m = tab(d)["metrics"]
        self.assertEqual((m["records"], m["routes"], m["narrators"]), (1, 1, 6))
        self.assertEqual(narrator(d, IDS[MUAWIYA])["levels"], [3])
        gone = narrator(d, IDS[AMASH])
        self.assertEqual((gone["occurs"], gone["n_mentions"]), (False, 0), "kept in the register, no longer counted")
        self.assertEqual(m["register"]["without_occurrence"], 5)

    def test_a_new_name_is_an_unresolved_mention_until_it_is_registered(self):
        col = self.collection()
        col.add_record("book-a", "BKA-3", [chain(MUSLIM, "Wakīʿ ibn al-Jarrāḥ", HISHAM, URWA, AISHA)])
        d = col.build()
        self.assertEqual(tab(d)["metrics"]["unresolved_mentions"], 1)
        self.assertEqual(tab(d)["metrics"]["narrators"], 9, "not counted as a person")
        col.register(base_register(identity("N100500", "Wakīʿ ibn al-Jarrāḥ")))
        d = col.build()
        self.assertEqual((tab(d)["metrics"]["unresolved_mentions"], tab(d)["metrics"]["narrators"]), (0, 10))
        self.assertEqual(narrator(d, "N100500")["levels"], [3])

    def test_adding_an_alias_resolves_a_mention_without_adding_a_person(self):
        col = self.collection()
        col.add_record("book-a", "BKA-3", [chain(MUSLIM, ALI, "Hishām ibn ʿUrwa al-Qurashī", URWA, AISHA)])
        before = tab(col.build())["metrics"]
        self.assertEqual(before["unresolved_mentions"], 1)
        col.register(base_register(without=(HISHAM,)) + identity(
            IDS[HISHAM], HISHAM, aliases=["Hishām ibn ʿUrwa ibn al-Zubayr", "Hisham ibn Urwa", "Hishām ibn ʿUrwa al-Qurashī"]))
        d = col.build()
        after = tab(d)["metrics"]
        self.assertEqual((after["unresolved_mentions"], after["narrators"]), (0, before["narrators"]))
        self.assertEqual(narrator(d, IDS[HISHAM])["n_mentions"], 2)

    def test_recording_a_classification_moves_the_narrator_out_of_the_awaiting_group(self):
        col = self.collection()
        self.assertEqual(tab(col.build())["metrics"]["assigned"], 0)
        col.tabaqat(col.config.joinpath("tabaqat.toml").read_text(encoding="utf-8") + assertion(IDS[HISHAM], 5, "من الخامسة"))
        m = tab(col.build())["metrics"]
        self.assertEqual((m["assigned"], m["awaiting_classification"]), (1, m["narrators"] - 1))

    def test_a_supplementary_row_and_a_profile_show_in_the_next_build(self):
        col = self.collection()
        d0 = col.build()
        self.assertEqual((route(d0, "BKA-1#r1")["status"], narrator(d0, IDS[HISHAM])["research"]), ("exact", "no-profile"))
        col.write("munqati_reports/list.md", BREAK)
        col.write("narrators/N000001-hisham.md", "# Hishām\n\nResearch text.\n")
        d1 = col.build()
        self.assertEqual((route(d1, "BKA-1#r1")["status"], narrator(d1, IDS[HISHAM])["research"]), ("partial", "researched"))
        col.remove("munqati_reports/list.md")
        col.remove("narrators/N000001-hisham.md")
        self.assertEqual(dumps(col.build()["tabaqat.json"]), dumps(d0["tabaqat.json"]), "removing them restores the dataset")


class TestValidationBeforePublication(DatasetCase):
    def tampered(self, change) -> list[str]:
        datasets = copy.deepcopy(self.collection(assertions=assertion(IDS[HISHAM], 5, "من الخامسة")).build())
        change(tab(datasets))
        return validate(datasets)

    def test_a_consistent_dataset_passes(self):
        self.assertEqual(validate(self.collection().build()), [])

    def test_a_person_listed_twice_is_refused(self):
        errors = self.tampered(lambda t: t["narrators"].append(copy.deepcopy(t["narrators"][0])))
        self.assertTrue(any("listed twice" in e for e in errors))

    def test_counts_that_disagree_with_the_lists_are_refused(self):
        self.assertTrue(self.tampered(lambda t: t["metrics"].__setitem__("narrators", t["metrics"]["narrators"] + 1)))
        self.assertTrue(self.tampered(lambda t: t["metrics"].__setitem__("records", 99)))
        self.assertTrue(self.tampered(lambda t: t["metrics"].__setitem__("unresolved_mentions", 3)))
        self.assertTrue(self.tampered(lambda t: t["routes"].pop()))

    def test_a_generation_without_a_quoted_accepted_assertion_is_refused(self):
        def strip(t):
            next(n for n in t["narrators"] if n["id"] == IDS[HISHAM])["assertions"] = []
        self.assertTrue(any("without an accepted, quoted assertion" in e for e in self.tampered(strip)))

    def test_a_level_given_to_a_position_that_has_none_is_refused(self):
        def invent(t):
            r = t["routes"][0]
            r["m"][0]["ls"], r["m"][0]["lv"] = "unanchored", 7
        self.assertTrue(any("not exact" in e for e in self.tampered(invent)))

    def test_a_mention_of_an_unknown_person_is_refused(self):
        errors = self.tampered(lambda t: t["routes"][0]["m"][1].__setitem__("id", "N999999"))
        self.assertTrue(any("unknown narrator N999999" in e for e in errors))


class TestCommandLine(DatasetCase):
    def run_cli(self, col, *extra) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = generate_dashboard_data.main(["--repo-root", str(col.root), "--no-history",
                                                   "--generated-at", "2000-01-01T00:00:00Z", *extra])
        return status, out.getvalue(), err.getvalue()

    def test_the_build_writes_the_datasets_of_both_dashboards(self):
        col = self.collection()
        status, out, _ = self.run_cli(col)
        self.assertEqual(status, 0)
        data = col.root / "dashboard" / "data"
        names = sorted(p.name for p in data.iterdir())
        for name in ("manifest.json", "summary.json", "occurrences.json", *TABAQAT_FILES):
            self.assertIn(name, names)
        metrics = json.loads((data / "tabaqat.json").read_text(encoding="utf-8"))["metrics"]
        self.assertEqual((metrics["records"], metrics["routes"], metrics["narrators"]), (2, 2, 9))
        self.assertIn("Identified narrators:          9 people", out)

    def test_check_mode_writes_nothing(self):
        col = self.collection()
        status, out, _ = self.run_cli(col, "--check")
        self.assertEqual(status, 0)
        self.assertFalse((col.root / "dashboard" / "data").exists())
        self.assertIn("no files written", out)

    def test_a_failing_build_exits_with_an_error_and_keeps_the_last_good_data(self):
        col = self.collection()
        self.assertEqual(self.run_cli(col)[0], 0)
        data = col.root / "dashboard" / "data"
        good = {p.name: p.read_bytes() for p in data.iterdir()}
        # The same alias accepted for two different people: publication is blocked.
        col.register(base_register(identity("N100900", "Hishām ibn ʿUrwa al-Thānī", aliases=["Hisham ibn Urwa"])))
        status, _, err = self.run_cli(col)
        self.assertEqual(status, 1)
        self.assertIn("register-conflicting-alias", err)
        self.assertEqual({p.name: p.read_bytes() for p in data.iterdir()}, good, "nothing was overwritten")

    def test_unfinished_research_does_not_fail_the_build(self):
        col = self.collection()
        col.add_record("book-a", "BKA-3", [chain(MUSLIM, "Wakīʿ ibn al-Jarrāḥ", "[upper chain omitted]", URWA)])
        col.write("narrators/N000005-abu-muawiya.md", "")
        col.write("munqati_reports/list.md", BREAK.replace("BKA-1", "BKA-404"))
        status, out, _ = self.run_cli(col, "--check")
        self.assertEqual(status, 0)
        self.assertIn("1 unresolved mention kept apart", out)


class TestNarrowConsole(DatasetCase):
    """The tools print transliterated and Arabic names; a console that cannot show them must not stop a build."""

    def run_ascii(self, script: str, col, *args) -> subprocess.CompletedProcess:
        env = {**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
        tool = Path(generate_dashboard_data.__file__).with_name(script)
        return subprocess.run([sys.executable, str(tool), "--repo-root", str(col.root), *args],
                              env=env, capture_output=True, timeout=120)

    def test_the_generator_prints_an_escape_instead_of_failing(self):
        col = self.collection()
        done = self.run_ascii("generate_dashboard_data.py", col, "--no-history",
                              "--generated-at", "2000-01-01T00:00:00Z")
        self.assertEqual(done.returncode, 0, done.stderr.decode("ascii", "replace"))
        self.assertIn(b"Isn\\u0101d occurrences", done.stdout)
        self.assertTrue((col.root / "dashboard" / "data" / "tabaqat.json").is_file())

    def test_the_register_helper_prints_an_escape_instead_of_failing(self):
        col = self.collection()
        col.add_record("book-a", "BKA-3", [chain(MUSLIM, "Wakīʿ ibn al-Jarrāḥ", URWA, AISHA)])
        done = self.run_ascii("suggest_register_entries.py", col)
        self.assertEqual(done.returncode, 0, done.stderr.decode("ascii", "replace"))
        self.assertIn(b"Wak\\u012b\\u02bf ibn al-Jarr\\u0101\\u1e25", done.stdout)


if __name__ == "__main__":
    unittest.main()
