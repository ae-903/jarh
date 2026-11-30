"""Deduplication scenarios required by the project specification (tests 1-10)."""

import unittest

from helpers import A, B, C, D, E, F, G, H, Collection, chain, summary


class DedupTestCase(unittest.TestCase):
    def setUp(self):
        self.col = Collection()

    def tearDown(self):
        self.col.cleanup()


class TestSpecificationExample(DedupTestCase):
    def test_hypothetical_four_books(self):
        # Book A, B, D: A -> B -> C -> D ; Book C: A -> B -> E -> D
        self.col.add_record("book-a", "BKA-1", [chain(A, B, C, D)])
        self.col.add_record("book-b", "BKB-1", [chain(A, B, C, D)])
        self.col.add_record("book-c", "BKC-1", [chain(A, B, E, D)])
        self.col.add_record("book-d", "BKD-1", [chain(A, B, C, D)])
        s = summary(self.col.build())
        self.assertEqual(s["occurrences"], 4)
        self.assertEqual(s["unique_complete"], 2)
        self.assertEqual(s["duplicate_occurrences"], 2)
        self.assertEqual(s["distinct_repeated"], 1)
        self.assertEqual(s["cross_source_chains"], 1)
        self.assertEqual(s["source_exclusive_chains"], 1)


class TestScenarios(DedupTestCase):
    def test_1_identical_chain_in_three_books(self):
        for prefix in ("BKA", "BKB", "BKC"):
            self.col.add_record(prefix.lower(), f"{prefix}-1", [chain(A, B, C, D)])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["occurrences"], 3)
        self.assertEqual(s["unique_complete"], 1)
        self.assertEqual(s["duplicate_occurrences"], 2)
        self.assertEqual(s["cross_source_chains"], 1)
        chain_row = data["chains.json"]["confirmed"]["complete"][0]
        self.assertEqual(chain_row["n_src"], 3)
        self.assertEqual(chain_row["duplicate_class"], "confirmed duplicate across sources")
        # The audit explains the grouping position by position.
        group = data["audit.json"]["duplicate_groups"][0]
        self.assertEqual(len(group["occurrences"]), 3)
        self.assertEqual(len(group["positions"]), 4)

    def test_2_chains_differing_by_one_narrator(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D)])
        self.col.add_record("bkb", "BKB-1", [chain(A, B, E, D)])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["occurrences"], 2)
        self.assertEqual(s["unique_complete"], 2)
        relations = data["audit.json"]["overlaps"]["confirmed"]["relation_counts"]
        self.assertEqual(relations.get("differs-by-one-narrator"), 1)

    def test_3_documented_alias_is_recognised(self):
        # Record 1 writes a short form but its own chain list documents the full name.
        self.col.add_record("bka", "BKA-1", ["Test Compiler al-Mujarrib → Ḥabīb → " + chain(B, C)],
                            chain_lists=[[f"{A}", B, C]])
        self.col.add_record("bkb", "BKB-1", ["Test Compiler al-Mujarrib → " + chain(A, B, C)],
                            chain_lists=[[A, B, C]])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["unique_complete"], 1, "documented in-record expansion should resolve the alias")
        self.assertEqual(s["duplicate_occurrences"], 1)

    def test_3b_register_alias_is_recognised(self):
        self.col.add_record("bka", "BKA-1", [chain("Ḥabīb al-Kūfī", B, C)])
        self.col.add_record("bkb", "BKB-1", [chain(A, B, C)])
        self.assertEqual(summary(self.col.build())["unique_complete"], 2)
        self.col.register(f'''
            [[identity]]
            name = "{A}"
            aliases = ["Ḥabīb al-Kūfī"]
            status = "confirmed"
            evidence = "test"
        ''')
        self.assertEqual(summary(self.col.build())["unique_complete"], 1)

    def test_4_same_narrators_different_order(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D)])
        self.col.add_record("bkb", "BKB-1", [chain(A, C, B, D)])
        s = summary(self.col.build())
        self.assertEqual(s["unique_complete"], 2)
        self.assertEqual(s["duplicate_occurrences"], 0)

    def test_5_ambiguous_identity_is_not_merged(self):
        # "Ibrāhīm" alone is a short name form; it is not merged across records.
        self.col.add_record("bka", "BKA-1", [chain(A, B, "Ibrāhīm", D)])
        self.col.add_record("bkb", "BKB-1", [chain(A, B, "Ibrāhīm", D)])
        data = self.col.build()
        conf, prov = summary(data, "confirmed"), summary(data, "provisional")
        self.assertEqual(conf["unique_complete"], 2)
        self.assertEqual(conf["occurrences_identity_unresolved"], 2)
        self.assertEqual(conf["occurrences_classified"], 0)
        # The provisional standard reports them as a potential duplicate requiring review.
        self.assertEqual(prov["unique_complete"], 1)
        self.assertEqual(len(data["audit.json"]["potential_duplicates"]), 1)
        review = {r["form"]: r for r in data["audit.json"]["identity_review"]}
        self.assertEqual(review["Ibrāhīm"]["occurrences"], 2)

    def test_5b_similar_specific_names_are_never_merged(self):
        self.col.add_record("bka", "BKA-1", [chain(A, "Ḥammād ibn Salama al-Baṣrī", C)])
        self.col.add_record("bkb", "BKB-1", [chain(A, "Ḥammād ibn Zayd al-Baṣrī", C)])
        data = self.col.build()
        self.assertEqual(summary(data, "confirmed")["unique_complete"], 2)
        self.assertEqual(summary(data, "provisional")["unique_complete"], 2)

    def test_6_partial_overlap_is_not_a_duplicate(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D, E)], compiler=A, chain_lists=[[B, C, D, E]])
        self.col.add_record("bkb", "BKB-1", [chain(F, "[Unspecified upper chain]", D, E)], compiler=F,
                            chain_lists=[[D, E]])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["unique_complete"], 2)
        self.assertEqual(s["duplicate_occurrences"], 0)
        self.assertEqual(s["occurrences_incomplete"], 1)
        self.assertEqual(s["unique_core"], 2, "an incomplete core must not merge with a complete one")
        pairs = data["audit.json"]["overlaps"]["confirmed"]["pairs"]
        self.assertTrue(any("common-ending" in p["relations"] for p in pairs))

    def test_7_different_compiler_side_segments(self):
        self.col.add_record("bka", "BKA-1", [chain(G, B, C, D)], compiler=G, chain_lists=[[B, C, D]])
        self.col.add_record("bkb", "BKB-1", [chain(H, B, C, D)], compiler=H, chain_lists=[[B, C, D]])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["unique_complete"], 2)
        self.assertEqual(s["unique_core"], 1)
        self.assertEqual(s["chains_differing_only_compiler_side"], 2)
        relations = data["audit.json"]["overlaps"]["confirmed"]["relation_counts"]
        self.assertEqual(relations.get("same-core-different-compiler-side"), 1)
        core = data["chains.json"]["confirmed"]["core"][0]
        self.assertEqual(core["n_src"], 2)

    def test_8_repeated_reference_to_same_source_occurrence(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D)])
        # A second file with the same narration ID (same source occurrence).
        self.col.add("bka-copy", "BKA-1", self.col.narrations.joinpath("bka", "BKA-1.md").read_text(encoding="utf-8"),
                     filename="BKA-1-copy.md")
        # A later book reproducing the chain of BKA-1.
        self.col.add_record("bkm", "BKM-9", [chain(A, B, C, D)],
                            flow_notes=["This work does not reproduce the isnad. The following chain is from the corresponding narration (BKA-1)."])
        data = self.col.build()
        s = summary(data)
        self.assertEqual(s["occurrences_recorded"], 3)
        self.assertEqual(s["occurrences"], 1)
        self.assertEqual(s["unique_complete"], 1)
        excluded = data["audit.json"]["excluded_occurrences"]
        self.assertEqual({e["narration_id"] for e in excluded}, {"BKA-1", "BKM-9"})
        self.assertTrue(all(e["path"] for e in excluded))

    def test_9_new_duplicate_occurrence(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D)])
        self.col.add_record("bkb", "BKB-1", [chain(E, F, G)])
        before = summary(self.col.build())
        self.col.add_record("bkc", "BKC-1", [chain(A, B, C, D)])
        after_data = self.col.build()
        after = summary(after_data)
        self.assertEqual(after["occurrences"], before["occurrences"] + 1)
        self.assertEqual(after["unique_complete"], before["unique_complete"])
        self.assertEqual(after["duplicate_occurrences"], before["duplicate_occurrences"] + 1)
        self.assertEqual(after["cross_source_chains"], before["cross_source_chains"] + 1)
        cells = after_data["sources.json"]["overlap"]["confirmed"]["complete"]["cells"]
        self.assertEqual([(c["a"], c["b"], c["shared"]) for c in cells], [("BKA", "BKC", 1)])

    def test_10_new_unique_chain(self):
        self.col.add_record("bka", "BKA-1", [chain(A, B, C, D)])
        before_data = self.col.build()
        before = summary(before_data)
        self.col.add_record("bkb", "BKB-1", [chain(E, F, G, H)])
        after_data = self.col.build()
        after = summary(after_data)
        self.assertEqual(after["occurrences"], before["occurrences"] + 1)
        self.assertEqual(after["unique_complete"], before["unique_complete"] + 1)
        self.assertGreater(after["relationships_distinct"], before["relationships_distinct"])
        names = {i["display"] for i in after_data["narrators.json"]["identities"]}
        self.assertTrue({E, F, G, H} <= names)


class TestCoupledNarrators(DedupTestCase):
    def test_slash_junction_expands_to_attested_routes_only(self):
        self.col.add_record("bka", "BKA-1", [f"{A} → {B} / {C} → {D} → {E}"])
        data = self.col.build()
        occs = data["occurrences.json"]["occurrences"]
        self.assertEqual(len(occs), 2)
        seqs = {tuple(m["n"] for m in o["m"]) for o in occs}
        self.assertEqual(seqs, {(A, B, D, E), (A, C, D, E)})
        self.assertTrue(all("coupled-narrators" in o["flags"] for o in occs))

    def test_bracketed_parallel_branches(self):
        self.col.add_record("bka", "BKA-1", [f"{A} → [{B} → {C}] / [{D} → {E}] → {F}"])
        occs = self.col.build()["occurrences.json"]["occurrences"]
        seqs = {tuple(m["n"] for m in o["m"]) for o in occs}
        self.assertEqual(seqs, {(A, B, C, F), (A, D, E, F)})


if __name__ == "__main__":
    unittest.main()
