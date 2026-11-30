"""Automatic-update behaviour: the data always reflects the current narrations/ content."""

import shutil
import unittest

from helpers import A, B, C, D, E, F, G, H, Collection, chain, record_text, summary


class TestUpdates(unittest.TestCase):
    def setUp(self):
        self.col = Collection()
        self.col.add_record("book-a", "BKA-1", [chain(A, B, C, D)])
        self.col.add_record("book-a", "BKA-2", [chain(A, B, E, D)])
        self.col.add_record("book-b", "BKB-1", [chain(A, B, C, D)])

    def tearDown(self):
        self.col.cleanup()

    def test_adding_a_narration(self):
        before = summary(self.col.build())
        self.col.add_record("book-b", "BKB-2", [chain(F, G, H)])
        after = summary(self.col.build())
        self.assertEqual(after["narrations"], before["narrations"] + 1)
        self.assertEqual(after["occurrences"], before["occurrences"] + 1)

    def test_adding_an_isnad_to_an_existing_narration(self):
        before = summary(self.col.build())
        self.col.add("book-a", "BKA-1", record_text("BKA-1", [chain(A, B, C, D), chain(A, F, C, D)]))
        after = summary(self.col.build())
        self.assertEqual(after["narrations"], before["narrations"])
        self.assertEqual(after["occurrences"], before["occurrences"] + 1)
        self.assertEqual(after["narrations_multiple_isnad"], before["narrations_multiple_isnad"] + 1)

    def test_adding_a_new_narrator_updates_the_graph(self):
        before = self.col.build()
        self.col.add_record("book-b", "BKB-3", [chain(A, B, "Ṭalḥa ibn Muṣarrif al-Yāmī", D)])
        after = self.col.build()
        names = {i["display"] for i in after["narrators.json"]["identities"]}
        self.assertIn("Ṭalḥa ibn Muṣarrif al-Yāmī", names)
        self.assertEqual(summary(after)["narrators_identified"], summary(before)["narrators_identified"] + 1)
        edges = {(a, b) for a, b, *_ in after["stats.json"]["confirmed"]["top_edges"]}
        talha = next(i["id"] for i in after["narrators.json"]["identities"] if i["display"].startswith("Ṭalḥa"))
        self.assertTrue(any(talha in e for e in edges))

    def test_adding_a_new_hadith_book_and_folder(self):
        before = self.col.build()
        self.col.readme("new-collection", "New Collection", prefix="NEW")
        self.col.add_record("new-collection", "NEW-7", [chain(E, F, G)])
        after = self.col.build()
        src_before = {s["source_id"] for s in before["sources.json"]["sources"]}
        src_after = {s["source_id"] for s in after["sources.json"]["sources"]}
        self.assertEqual(src_after - src_before, {"NEW"})
        folders = {f["folder"] for f in after["stats.json"]["confirmed"]["per_folder"]}
        self.assertIn("new-collection", folders)

    def test_editing_a_chain_updates_its_classification(self):
        before = self.col.build()
        old_id = next(o["c"]["chain"] for o in before["occurrences.json"]["occurrences"] if o["narration_id"] == "BKB-1")
        self.col.add("book-b", "BKB-1", record_text("BKB-1", [chain(A, B, E, D)]))
        after = self.col.build()
        new_id = next(o["c"]["chain"] for o in after["occurrences.json"]["occurrences"] if o["narration_id"] == "BKB-1")
        self.assertNotEqual(old_id, new_id)
        partner = next(o["c"]["chain"] for o in after["occurrences.json"]["occurrences"] if o["narration_id"] == "BKA-2")
        self.assertEqual(new_id, partner)

    def test_deleting_a_narration_removes_its_data(self):
        (self.col.narrations / "book-a" / "BKA-2.md").unlink()
        data = self.col.build()
        self.assertNotIn("BKA-2", {o["narration_id"] for o in data["occurrences.json"]["occurrences"]})
        self.assertEqual(summary(data)["narrations"], 2)

    def test_deleting_final_occurrence_of_a_unique_chain(self):
        before = summary(self.col.build())
        (self.col.narrations / "book-a" / "BKA-2.md").unlink()   # the only A-B-E-D chain
        after = summary(self.col.build())
        self.assertEqual(after["unique_complete"], before["unique_complete"] - 1)

    def test_deleting_one_of_several_duplicates(self):
        before = summary(self.col.build())
        (self.col.narrations / "book-b" / "BKB-1.md").unlink()   # A-B-C-D remains in BKA-1
        after = summary(self.col.build())
        self.assertEqual(after["occurrences"], before["occurrences"] - 1)
        self.assertEqual(after["unique_complete"], before["unique_complete"])
        self.assertEqual(after["cross_source_chains"], before["cross_source_chains"] - 1)

    def test_renaming_or_moving_files_does_not_create_duplicates(self):
        before = self.col.build()
        src = self.col.narrations / "book-a" / "BKA-1.md"
        dest = self.col.narrations / "moved" / "deeper" / "renamed-file.md"
        dest.parent.mkdir(parents=True)
        shutil.move(str(src), str(dest))
        after = self.col.build()
        for key in ("occurrences", "unique_complete", "duplicate_occurrences", "cross_source_chains"):
            self.assertEqual(summary(after)[key], summary(before)[key], key)
        chain_ids = lambda d: sorted(c["id"] for c in d["chains.json"]["confirmed"]["complete"])  # noqa: E731
        self.assertEqual(chain_ids(before), chain_ids(after), "chain identifiers must not depend on file location")

    def test_only_narrations_directory_is_read(self):
        before = summary(self.col.build())
        other = self.col.root / "narrators"
        other.mkdir()
        (other / "N000001-someone.md").write_text(record_text("ZZZ-1", [chain(E, F, G)]), encoding="utf-8")
        (self.col.root / "README.md").write_text(record_text("ZZZ-2", [chain(E, F, G)]), encoding="utf-8")
        after = summary(self.col.build())
        self.assertEqual(after["narrations"], before["narrations"])
        self.assertEqual(after["occurrences"], before["occurrences"])

    def test_readme_and_non_markdown_files_are_not_narrations(self):
        self.col.readme("book-a", "Book A", prefix="BKA")
        (self.col.narrations / "book-a" / "scan.pdf").write_bytes(b"%PDF-1.4")
        data = self.col.build()
        self.assertEqual(summary(data)["narrations"], 3)
        skipped = {i["path"] for i in data["quality.json"]["issues"] if i["code"] == "file-not-parsed"}
        self.assertEqual(skipped, {"narrations/book-a/scan.pdf"})


if __name__ == "__main__":
    unittest.main()
