"""Inputs beside the narration records: supplementary lists, narrator profiles, the file inventory."""

import unittest

from helpers import record_text, summary
from tabaqat_fixtures import (AISHA, ALI, COLLECTIONS, HISHAM, IDS, MUSLIM, URWA, YAHYA, ZUHRI, assertion, chain,
                              collection, levels, narrator, review_items, route, tab)

EXACT = chain(MUSLIM, ALI, HISHAM, URWA, AISHA)
BROKEN = chain(MUSLIM, YAHYA, HISHAM, AISHA)
ENDS_AT_URWA = chain(MUSLIM, ALI, HISHAM, URWA)


def table(rows: list[tuple], header=("Narration ID", "Where the break is", "Evidence")) -> str:
    lines = ["# A supplementary list", "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for nid, *cells in rows:
        lines.append("| " + " | ".join([f"[{nid}](https://example.org/{nid}.md)", *cells]) + " |")
    return "\n".join(lines) + "\n"


def munqati(*rows) -> str:
    return table([(nid, where, "Evidence text.") for nid, where in rows])


def mursal(*rows) -> str:
    return table(list(rows), header=("Narration ID", "Why it is mursal"))


def codes(datasets: dict) -> list[str]:
    return [i["code"] for i in datasets["quality.json"]["issues"]]


def files(datasets: dict) -> dict:
    return {f["path"]: f for f in datasets["tabaqat_review.json"]["files"]}


class InputCase(unittest.TestCase):
    def collection(self, **kwargs):
        col = collection(**kwargs)
        self.addCleanup(col.cleanup)
        return col


class TestSupplementaryLists(InputCase):
    def test_rows_annotate_existing_records_and_never_add_reports(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN])
        col.add_record("book-a", "BKA-2", [ENDS_AT_URWA])
        before = col.build()
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha. His father is missing.")))
        col.write("mursal_reports/list.md", mursal(("BKA-2", "Ends at ʿUrwa ibn al-Zubayr (a Successor).")))
        after = col.build()
        for key in ("records", "routes", "routes_independent", "narrators", "mentions"):
            self.assertEqual(tab(after)["metrics"][key], tab(before)["metrics"][key], key)
        self.assertEqual(summary(after)["narrations"], summary(before)["narrations"])
        self.assertEqual(summary(after)["occurrences"], summary(before)["occurrences"])
        self.assertEqual(len(after["narrations.json"]), len(before["narrations.json"]))
        m = tab(after)["metrics"]
        self.assertEqual((m["annotations"], m["annotated_records"]), ({"munqati": 1, "mursal": 1}, 2))
        self.assertEqual([r["ann"] for r in tab(after)["records"]], [["munqati:BKA-1"], ["mursal:BKA-2"]])

    def test_two_lists_about_one_record_are_two_annotations_of_one_record(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [chain(MUSLIM, YAHYA, HISHAM)])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Yaḥyā ibn Yaḥyā al-Naysābūrī → Hishām ibn ʿUrwa.")))
        col.write("mursal_reports/list.md", mursal(("BKA-1", "Ends at Hishām ibn ʿUrwa.")))
        m = tab(col.build())["metrics"]
        self.assertEqual((m["records"], m["annotated_records"], sum(m["annotations"].values())), (1, 1, 2))

    def test_a_break_is_attached_to_the_edge_the_list_names(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha. His father is missing.")))
        d = col.build()
        a = tab(d)["annotations"][0]
        self.assertEqual((a["id"], a["status"], a["narration_id"], a["line"]), ("munqati:BKA-1", "located", "BKA-1", 5))
        t = a["targets"][0]
        self.assertEqual((t["occurrence"], t["scope"], t["from"], t["to"], t["match"]), ("BKA-1#r1", "edge", 2, 3, "names"))
        r = route(d, "BKA-1#r1")
        self.assertEqual(r["ann"], [{"a": "munqati:BKA-1", "t": "munqati", "scope": "edge", "from": 2, "to": 3}])
        self.assertEqual(t["route"], r["key"])
        # The marked edge is not an established transmission: beyond it only lower bounds remain.
        self.assertEqual(r["status"], "partial")
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, ">=3"), (YAHYA, ">=2"), (HISHAM, ">=1"), (AISHA, "0")])
        self.assertEqual({m["ls"] for m in r["m"][:3]}, {"beyond-break"})

    def test_a_marked_break_is_not_counted_as_a_teacher_student_link(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN])
        col.add_record("book-a", "BKA-2", [EXACT])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha. His father is missing.")))
        d = col.build()
        h, a = narrator(d, IDS[HISHAM]), narrator(d, IDS[AISHA])
        self.assertEqual(h["teachers"], [{"id": IDS[URWA], "n": 1, "records": ["BKA-2"]}])
        self.assertEqual(h["broken_links"], [{"id": IDS[AISHA], "records": ["BKA-1"], "ann": ["munqati:BKA-1"]}])
        self.assertEqual([s["id"] for s in a["students"]], [IDS[URWA]], "no direct transmission from her to Hishām")
        self.assertEqual((h["levels"], h["lv"], h["lv_min"]), ([2], {"2": 1}, {"1": 1}))

    def test_an_annotation_stays_on_its_route_when_the_routes_are_reordered(self):
        results = []
        for order in ([EXACT, BROKEN], [BROKEN, EXACT]):
            col = self.collection()
            col.add_record("book-a", "BKA-1", order)
            col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha.")))
            d = col.build()
            target = tab(d)["annotations"][0]["targets"][0]
            r = next(x for x in tab(d)["routes"] if x["key"] == target["route"])
            other = next(x for x in tab(d)["routes"] if x["key"] != target["route"])
            results.append({"key": target["route"], "edge": (target["from"], target["to"]), "occurrence": target["occurrence"],
                            "names": [m["n"] for m in r["m"]], "levels": levels(d, r["id"]), "ann": r["ann"],
                            "other": (other["key"], other["status"], other["ann"])})
        first, second = results
        self.assertEqual((first["occurrence"], second["occurrence"]), ("BKA-1#r2", "BKA-1#r1"), "the route number moved")
        for field in ("key", "edge", "names", "levels", "ann", "other"):
            self.assertEqual(first[field], second[field], field)
        self.assertEqual(first["names"], [MUSLIM, YAHYA, HISHAM, AISHA])
        self.assertEqual(first["other"][1:], ("exact", []), "the other route is never annotated by mistake")

    def test_a_route_number_in_the_list_that_no_longer_fits_is_flagged_not_followed(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN, EXACT])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Second route: Hishām ibn ʿUrwa → ʿĀʾisha.")))
        d = col.build()
        a = tab(d)["annotations"][0]
        self.assertEqual((a["status"], a["targets"][0]["occurrence"]), ("located", "BKA-1#r1"), "attached by the names")
        self.assertIn("route 2", a["issues"][0])
        self.assertIn("annotation-needs-review", codes(d))

    def test_a_row_for_an_unknown_narration_is_reported_and_attached_to_nothing(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("munqati_reports/list.md", munqati(("BKA-9", "Hishām ibn ʿUrwa → ʿĀʾisha.")))
        d = col.build()
        a = tab(d)["annotations"][0]
        self.assertEqual((a["status"], a["targets"]), ("unknown-narration", []))
        self.assertIn("annotation-unknown-narration", codes(d))
        self.assertEqual(tab(d)["metrics"]["records"], 1, "the row is not a report")
        self.assertEqual(tab(d)["metrics"]["annotated_records"], 0)
        self.assertEqual(route(d, "BKA-1#r1")["status"], "exact")
        self.assertTrue(any("BKA-9" in i["title"] for i in review_items(d, "annotations")))
        self.assertEqual(d["tabaqat_review.json"]["blocking"], [])

    def test_an_edge_the_record_does_not_have_is_reported_not_guessed(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Yaḥyā ibn Yaḥyā al-Naysābūrī → ʿĀʾisha.")))
        d = col.build()
        a = tab(d)["annotations"][0]
        self.assertEqual((a["status"], a["targets"]), ("unlocated", []))
        self.assertIn("annotation-edge-not-located", codes(d))
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["ann"]), ("exact", []), "no edge of the route is marked")
        self.assertEqual(narrator(d, IDS[HISHAM])["broken_links"], [])

    def test_where_a_chain_ends_is_a_label_and_leaves_the_levels_alone(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [ENDS_AT_URWA])
        col.add_record("book-a", "BKA-2", [EXACT])
        col.write("mursal_reports/list.md", mursal(("BKA-1", "Ends at ʿUrwa ibn al-Zubayr (a Successor), in his own words.")))
        d = col.build()
        t = tab(d)["annotations"][0]["targets"][0]
        self.assertEqual((t["occurrence"], t["scope"], t["from"], t["to"]), ("BKA-1#r1", "terminal", None, 3))
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["anchored"]), ("unanchored", False))
        self.assertNotIn(IDS[AISHA], [m["id"] for m in r["m"]], "the label does not supply the Companion")
        self.assertEqual(route(d, "BKA-2#r1")["status"], "exact")
        self.assertEqual(tab(d)["annotation_types"]["mursal"]["effect"], "label")

    def test_a_list_without_a_table_is_reported(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("munqati_reports/list.md", "# Munqaṭiʿ\n\nThe table has not been written yet.\n")
        d = col.build()
        self.assertIn("annotation-no-table", codes(d))
        self.assertEqual(files(d)["munqati_reports/list.md"]["status"], "not-read")
        self.assertEqual(tab(d)["annotations"], [])

    def test_removing_a_row_removes_the_annotation_and_restores_the_levels(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha.")))
        self.assertEqual(route(col.build(), "BKA-1#r1")["status"], "partial")
        col.write("munqati_reports/list.md", munqati())
        d = col.build()
        self.assertEqual((route(d, "BKA-1#r1")["status"], tab(d)["metrics"]["annotations"]), ("exact", {}))


class TestProfiles(InputCase):
    STRUCTURED = ("ʿUrwa ibn al-Zubayr — عروة بن الزبير\nNarrator ID: N000002\nDeath: 94 AH\nJarḥ and related evidence\n"
                  "Irsāl\nN000002-E001 — A critic\nResearch summary: He related what he had not heard.\n"
                  "Source: A book, 1:2.\n")

    def test_a_profile_is_joined_to_its_narrator_by_the_permanent_id(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000002-any-file-name-at-all.md", self.STRUCTURED)
        d = col.build()
        n = narrator(d, IDS[URWA])
        self.assertEqual((n["research"], n["death"]), ("researched", "94 AH"))
        self.assertEqual((n["profile"]["state"], n["profile"]["entries"], n["profile"]["path"]),
                         ("content", 1, "narrators/N000002-any-file-name-at-all.md"))
        full = d["tabaqat_profiles.json"]["profiles"][IDS[URWA]]
        self.assertEqual([(e["id"], e["section"], e["critic"], e["sources"]) for e in full["entries"]],
                         [("N000002-E001", "Irsāl", "A critic", ["A book, 1:2."])])
        self.assertEqual(tab(d)["metrics"]["profiles"], {"total": 1, "researched": 1, "empty": 0})
        self.assertEqual(narrator(d, IDS[HISHAM])["research"], "no-profile")

    def test_criticism_is_shown_as_evidence_and_never_turned_into_a_classification(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000002-urwa.md", self.STRUCTURED)
        n = narrator(col.build(), IDS[URWA])
        self.assertEqual((n["tabaqa"], n["state"]), (None, "awaiting"))
        self.assertFalse({"grade", "reliability", "rating", "verdict"} & set(n))

    def test_an_empty_profile_means_research_is_awaited_and_blocks_nothing(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000001-hisham.md", "")
        self.assertEqual(col.problems(), [])
        d = col.build()
        n = narrator(d, IDS[HISHAM])
        self.assertEqual((n["research"], n["profile"]["state"]), ("profile-empty", "empty"))
        self.assertIn("profile-awaiting-research", codes(d))
        self.assertEqual(tab(d)["metrics"]["profiles"], {"total": 1, "researched": 0, "empty": 1})
        self.assertTrue(any(i.get("code") == "profile-awaiting-research" for i in review_items(d, "profiles")))
        self.assertEqual(d["tabaqat_review.json"]["blocking"], [])

    def test_a_profile_without_extension_is_still_read(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000002-urwa", self.STRUCTURED)
        d = col.build()
        self.assertEqual(narrator(d, IDS[URWA])["research"], "researched")
        self.assertIn("profile-missing-extension", codes(d))

    def test_a_profile_whose_id_is_not_in_the_register_is_listed_for_review(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N777777-nobody.md", "# Nobody\n\nText.\n")
        d = col.build()
        self.assertIn("profile-not-in-register", codes(d))
        self.assertNotIn("N777777", [n["id"] for n in tab(d)["narrators"]], "a profile does not create a person")
        self.assertTrue(any(i.get("code") == "profile-not-in-register" for i in review_items(d, "profiles")))

    def test_a_profile_file_without_an_id_is_not_read(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/hisham.md", "# Hishām\n\nText.\n")
        d = col.build()
        self.assertIn("profile-without-id", codes(d))
        self.assertEqual(files(d)["narrators/hisham.md"]["status"], "not-read")
        self.assertEqual(narrator(d, IDS[HISHAM])["research"], "no-profile")

    def test_one_id_used_by_two_profile_files_blocks_publication(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000001-a.md", "# Hishām\n\nText one.\n")
        col.write("narrators/N000001-b.md", "# Hishām again\n\nText two.\n")
        d = col.generate()
        self.assertEqual([i["code"] for i in d["quality.json"]["blocking"]], ["profile-duplicate-id"])
        self.assertTrue(col.problems())

    def test_a_profiled_narrator_without_any_occurrence_is_listed_but_not_counted(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrators/N000003-zuhri.md", "# al-Zuhrī\n\nResearch text about him.\n")
        d = col.build()
        z = narrator(d, IDS[ZUHRI])
        self.assertEqual((z["occurs"], z["research"], z["levels"]), (False, "researched", []))
        self.assertIn("profile-without-occurrence", codes(d))
        self.assertEqual(tab(d)["metrics"]["narrators"], 5, "only people with a recorded occurrence are counted")


class TestInventory(InputCase):
    def test_records_are_discovered_at_any_depth(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.add_record("book-a/part-two/deeper", "BKA-2", [BROKEN])
        col.add_record("a-new-book", "NEW-1", [ENDS_AT_URWA])
        d = col.build()
        self.assertEqual(sorted(r["id"] for r in tab(d)["records"]), ["BKA-1", "BKA-2", "NEW-1"])
        self.assertEqual(files(d)["narrations/book-a/part-two/deeper/BKA-2.md"]["status"], "read")
        self.assertEqual(sorted(s["id"] for s in tab(d)["sources"]), ["BKA", "NEW"])

    def test_a_file_in_an_unsupported_format_is_reported_not_ignored(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("narrations/book-a/BKA-2.docx", b"PK\x03\x04 not a text file")
        col.write("munqati_reports/list.xlsx", b"PK\x03\x04 not a text file")
        d = col.build()
        self.assertEqual(tab(d)["metrics"]["records"], 1)
        self.assertEqual(files(d)["munqati_reports/list.xlsx"]["status"], "unsupported")
        self.assertIn("unsupported-format", codes(d))
        self.assertIn("file-not-parsed", codes(d))
        listed = {i["path"] for i in review_items(d, "files")}
        self.assertLessEqual({"narrations/book-a/BKA-2.docx", "munqati_reports/list.xlsx"}, listed)
        self.assertEqual(d["tabaqat_review.json"]["blocking"], [])

    def test_a_folder_that_is_not_configured_is_reported_and_changes_no_count(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        before = tab(col.build())["metrics"]
        col.write("new_reports/NEW-9.md", record_text("NEW-9", [BROKEN]))
        d = col.build()
        self.assertEqual(tab(d)["metrics"], before)
        f = files(d)["new_reports/NEW-9.md"]
        self.assertEqual((f["status"], f["collection"]), ("not-configured", None))
        self.assertIn("directory-not-configured", codes(d))
        self.assertIn("new_reports/NEW-9.md", {i["path"] for i in review_items(d, "files")})

    def test_configuring_the_new_folder_makes_the_next_build_read_it(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [BROKEN])
        col.write("new_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha.")))
        self.assertEqual(tab(col.build())["annotations"], [])
        col.collections(COLLECTIONS + '\n[[collection]]\nid = "new"\npath = "new_reports"\nadapter = "annotation-table"\n'
                                      'annotation_type = "newtype"\n\n[annotation_type.newtype]\nlabel = "New list"\n'
                                      'effect = "break"\nlocator = "edge"\n')
        d = col.build()
        self.assertEqual([(a["id"], a["status"]) for a in tab(d)["annotations"]], [("newtype:BKA-1", "located")])
        self.assertEqual(files(d)["new_reports/list.md"]["status"], "read")
        self.assertEqual(tab(d)["annotation_types"]["newtype"]["label"], "New list")

    def test_reference_material_is_listed_and_not_machine_read(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.write("pdfs/master.pdf", b"%PDF-1.4")
        col.collections(COLLECTIONS + '\n[[collection]]\nid = "pdfs"\npath = "pdfs"\nadapter = "reference"\n')
        f = files(col.build())["pdfs/master.pdf"]
        self.assertEqual((f["status"], f["collection"]), ("not-read", "pdfs"))
        self.assertIn("kept for reference", f["detail"])

    def test_every_file_of_the_repository_is_accounted_for(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.readme("book-a", "Book A", "BKA")
        col.write("README.md", "# Repository\n")
        col.write("narrators/N000001-hisham.md", "# Hishām\n\nText.\n")
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿUrwa ibn al-Zubayr.")))
        col.write("elsewhere/data.csv", "a,b\n")
        listed = files(col.build())
        self.assertEqual(sorted(listed), ["README.md", "elsewhere/data.csv", "munqati_reports/list.md",
                                          "narrations/book-a/BKA-1.md", "narrations/book-a/README.md",
                                          "narrators/N000001-hisham.md"])
        self.assertEqual(listed["README.md"]["status"], "documentation")
        self.assertEqual(listed["narrations/book-a/README.md"]["status"], "documentation")

    def test_a_malformed_collection_entry_blocks_publication(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        col.collections(COLLECTIONS + '\n[[collection]]\nid = "broken"\npath = "somewhere"\nadapter = "spreadsheet"\n')
        self.assertIn("collection-malformed", [i["code"] for i in col.generate()["quality.json"]["blocking"]])
        col.collections(COLLECTIONS + '\n[[collection]]\nid = "mursal"\npath = "again"\nadapter = "reference"\n')
        self.assertIn("collection-duplicate", [i["code"] for i in col.generate()["quality.json"]["blocking"]])

    def test_a_configured_folder_that_does_not_exist_yet_is_only_a_warning(self):
        col = self.collection()
        col.add_record("book-a", "BKA-1", [EXACT])
        d = col.build()
        self.assertIn("collection-missing-directory", codes(d))
        self.assertEqual(d["tabaqat_review.json"]["blocking"], [])


class TestClassificationIsUnaffectedByOtherInputs(InputCase):
    def test_an_annotation_or_a_profile_never_changes_a_generation(self):
        col = self.collection(assertions=assertion(IDS[HISHAM], 5, "من الخامسة"))
        col.add_record("book-a", "BKA-1", [BROKEN])
        plain = narrator(col.build(), IDS[HISHAM])
        col.write("munqati_reports/list.md", munqati(("BKA-1", "Hishām ibn ʿUrwa → ʿĀʾisha.")))
        col.write("narrators/N000001-hisham.md", "# Hishām\n\nCriticism text.\n")
        after = narrator(col.build(), IDS[HISHAM])
        self.assertEqual((after["tabaqa"], after["state"], after["assertions"]),
                         (plain["tabaqa"], plain["state"], plain["assertions"]))
        self.assertEqual(after["tabaqa"], 5)


if __name__ == "__main__":
    unittest.main()
