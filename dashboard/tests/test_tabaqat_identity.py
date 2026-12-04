"""Canonical narrator identity: one person = one permanent ID, and nothing merges by resemblance."""

import unittest

from tabaqat_fixtures import (AISHA, HISHAM, IDS, MUAWIYA, MUSLIM, URWA, YAHYA, ZUHRI, chain, collection, identity,
                              narrator, review_items, route, tab)


class IdentityCase(unittest.TestCase):
    register_extra = ""
    without = ()

    def setUp(self):
        self.col = collection(self.register_extra, without=self.without)

    def tearDown(self):
        self.col.cleanup()

    def people(self, datasets) -> dict:
        """Counted people: accepted identities with at least one resolved mention."""
        return {n["id"]: n for n in tab(datasets)["narrators"] if n["occurs"] and n["identity"]["status"] == "accepted"}


class TestAliases(IdentityCase):
    def test_spellings_and_aliases_of_one_narrator_count_once(self):
        # Three written forms of Hishām ibn ʿUrwa, all of them global aliases of N000001.
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hishām ibn ʿUrwa ibn al-Zubayr", URWA, AISHA)])
        self.col.add_record("book-b", "BKB-1", [chain(YAHYA, "Hisham ibn Urwa", URWA, AISHA)])
        d = self.col.build()
        hisham = narrator(d, "N000001")
        self.assertEqual(hisham["n_mentions"], 3)
        self.assertEqual(sorted(f["form"] for f in hisham["forms"]),
                         sorted([HISHAM, "Hishām ibn ʿUrwa ibn al-Zubayr", "Hisham ibn Urwa"]))
        ids = [n["id"] for n in tab(d)["narrators"]]
        self.assertEqual(len(ids), len(set(ids)), "one ID is listed once")
        # Five people: Muslim, Yaḥyā, Hishām, ʿUrwa, ʿĀʾisha – the two extra spellings add nobody.
        self.assertEqual(tab(d)["metrics"]["narrators"], 5)
        self.assertEqual(set(self.people(d)), {IDS[MUSLIM], IDS[YAHYA], IDS[HISHAM], IDS[URWA], IDS[AISHA]})

    def test_the_recorded_form_is_kept_exactly_as_written(self):
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Hisham ibn Urwa", URWA, AISHA)])
        d = self.col.build()
        mention = route(d, "BKA-1#r1")["m"][1]
        self.assertEqual(mention["n"], "Hisham ibn Urwa")
        self.assertEqual(mention["id"], "N000001")
        self.assertEqual(mention["res"], "global-alias")

    def test_an_ambiguous_short_form_is_not_merged(self):
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hishām", URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(narrator(d, "N000001")["n_mentions"], 1)
        unresolved = tab(d)["unresolved"]
        self.assertEqual([(u["nid"], u["form"]) for u in unresolved], [("BKA-2", "Hishām")])
        # The register's Hishām is offered as a candidate, never applied.
        self.assertIn("N000001", [c["id"] for c in unresolved[0]["candidates"]])
        self.assertIsNone(route(d, "BKA-2#r1")["m"][1]["id"])

    def test_a_spelling_without_diacritics_is_only_a_candidate_until_it_is_an_alias(self):
        # "Urwa ibn al-Zubayr" resembles ʿUrwa ibn al-Zubayr but is not a recorded alias.
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, "Urwa ibn al-Zubayr", AISHA)])
        d = self.col.build()
        self.assertFalse(narrator(d, "N000002")["occurs"])
        u = tab(d)["unresolved"][0]
        self.assertEqual(u["form"], "Urwa ibn al-Zubayr")
        self.assertEqual([c["id"] for c in u["candidates"]], ["N000002"])
        self.assertIn("apart from diacritics", u["candidates"][0]["reason"])

    def test_unresolved_mentions_are_separate_units_and_are_not_people(self):
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Fulān ibn Fulān al-Majhūl", URWA, AISHA)])
        d = self.col.build()
        m = tab(d)["metrics"]
        self.assertEqual(m["unresolved_mentions"], 1)
        self.assertEqual(m["mentions"], {"resolved": 3, "unresolved": 1, "placeholder": 0})
        self.assertEqual(m["narrators"], 3)
        self.assertNotIn("Fulān ibn Fulān al-Majhūl", [n["name"] for n in tab(d)["narrators"]])
        self.assertEqual(len(review_items(d, "unresolved")), 1)


class TestDifferentPeople(IdentityCase):
    register_extra = (identity("N100300", "Hishām ibn Ḥassān") +
                      identity("N000029", "ʿAbd Allāh ibn Muʿāwiya al-Zubayrī",
                               scoped=[(["Abū Muʿāwiya"], ["BKB-1"])]) +
                      '[[distinct]]\nids = ["N000001", "N100300"]\nevidence = "Two men named Hishām."\n\n'
                      '[[distinct]]\nids = ["N000005", "N000029"]\nevidence = "Two men with the kunya Abū Muʿāwiya."\n')

    def test_namesakes_stay_two_people(self):
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hishām ibn Ḥassān", URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(narrator(d, "N000001")["n_mentions"], 1)
        self.assertEqual(narrator(d, "N100300")["n_mentions"], 1)
        self.assertEqual(tab(d)["metrics"]["narrators"], 5)
        # A distinct-person rule is reported as a note, never as a duplicate to merge.
        self.assertFalse(any({"N000001", "N100300"} <= set(i["ids"]) for i in review_items(d, "duplicates")))

    def test_a_shared_kunya_is_resolved_per_record_only(self):
        # "Abū Muʿāwiya" is al-Ḍarīr in BKA-1 by a scoped alias; in BKB-1 it is another man; in BKA-9 nobody says.
        self.col.register(self.col.config.joinpath("narrator_identities.toml").read_text(encoding="utf-8") +
                          identity("N100301", "Placeholder", evidence="Test.") .replace("Placeholder", "Ziyād ibn Ayyūb"))
        text = self.col.config.joinpath("narrator_identities.toml").read_text(encoding="utf-8")
        text = text.replace(identity("N000005", MUAWIYA, ["Abū Muʿāwiya Muḥammad ibn Khāzim"]),
                            identity("N000005", MUAWIYA, ["Abū Muʿāwiya Muḥammad ibn Khāzim"],
                                     scoped=[(["Abū Muʿāwiya"], ["BKA-1"])]))
        self.col.register(text)
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Abū Muʿāwiya", HISHAM, URWA, AISHA)])
        self.col.add_record("book-b", "BKB-1", [chain(YAHYA, "Abū Muʿāwiya", HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-9", [chain(MUSLIM, "Abū Muʿāwiya", HISHAM, URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(route(d, "BKA-1#r1")["m"][1]["id"], "N000005")
        self.assertEqual(route(d, "BKA-1#r1")["m"][1]["res"], "scoped-alias")
        self.assertEqual(route(d, "BKB-1#r1")["m"][1]["id"], "N000029")
        self.assertIsNone(route(d, "BKA-9#r1")["m"][1]["id"])
        self.assertEqual([u["nid"] for u in tab(d)["unresolved"]], ["BKA-9"])


class TestResolutionOrder(IdentityCase):
    register_extra = (identity("N100300", "Hishām ibn Ḥassān", scoped=[(["Hishām"], ["BKA-1", "BKA-2", "BKA-3"])]) +
                      '[[mapping]]\nrecord = "BKA-2"\nposition = 2\nid = "N000001"\n'
                      'evidence = "The record\'s commentary names him as the son of ʿUrwa."\n\n')

    def setUp(self):
        super().setUp()
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Hishām", URWA, AISHA)])
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hishām", URWA, AISHA)])
        self.col.add_record("book-a", "BKA-3", [chain(MUSLIM, "Hishām (N000001)", URWA, AISHA)])

    def test_scoped_alias_then_mapping_then_explicit_id(self):
        d = self.col.build()
        get = lambda occ: (route(d, occ)["m"][1]["id"], route(d, occ)["m"][1]["res"])
        self.assertEqual(get("BKA-1#r1"), ("N100300", "scoped-alias"))      # only the scoped alias applies
        self.assertEqual(get("BKA-2#r1"), ("N000001", "mapping"))            # a reviewed mapping outranks it
        self.assertEqual(get("BKA-3#r1"), ("N000001", "explicit-id"))        # an ID written in the file outranks it too

    def test_an_id_in_the_file_that_contradicts_an_accepted_mapping_is_a_blocking_conflict(self):
        path = self.col.config / "narrator_identities.toml"
        self.col.register(path.read_text(encoding="utf-8") +
                          '[[mapping]]\nrecord = "BKA-3"\nform = "Hishām"\nid = "N100300"\nevidence = "Test."\n')
        d = self.col.generate()
        self.assertIn("explicit-id-mapping-conflict", [i["code"] for i in d["quality.json"]["blocking"]])
        self.assertTrue(self.col.problems())
        # The same mapping agreeing with the file is no problem at all.
        self.col.register(path.read_text(encoding="utf-8").replace('form = "Hishām"\nid = "N100300"', 'form = "Hishām"\nid = "N000001"'))
        self.assertEqual(self.col.problems(), [])

    def test_a_scoped_alias_outranks_a_global_alias(self):
        # "Hishām ibn ʿUrwa" is a global alias of N000001; a scoped alias for one record decides that record.
        text = self.col.config.joinpath("narrator_identities.toml").read_text(encoding="utf-8")
        self.col.register(text + identity("N100302", "Hishām ibn ʿUrwa al-Thānī", evidence="Test: a later namesake.",
                                          extra="name_is_alias = false",
                                          scoped=[([HISHAM], ["BKA-4"])]))
        self.col.add_record("book-a", "BKA-4", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-5", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(route(d, "BKA-4#r1")["m"][1]["id"], "N100302")
        self.assertEqual(route(d, "BKA-5#r1")["m"][1]["id"], "N000001")


class TestRegisterIntegrity(IdentityCase):
    """Errors that would change who is counted as whom stop publication."""

    def blocked(self, code: str) -> list[str]:
        d = self.col.generate()
        codes = [i["code"] for i in d["quality.json"]["blocking"]]
        self.assertIn(code, codes)
        self.assertTrue(d["tabaqat_review.json"]["blocking"], "the Review view shows the blocking error")
        problems = self.col.problems()
        self.assertTrue(any(code in p for p in problems), problems)
        return problems

    def add_to_register(self, text: str) -> None:
        path = self.col.config / "narrator_identities.toml"
        self.col.register(path.read_text(encoding="utf-8") + text)

    def setUp(self):
        super().setUp()
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, URWA, AISHA)])

    def test_the_fixture_itself_is_publishable(self):
        self.assertEqual(self.col.problems(), [])

    def test_an_alias_accepted_for_two_people_blocks_publication(self):
        self.add_to_register(identity("N100300", "Hishām ibn Ḥassān", aliases=["Hisham ibn Urwa"]))
        problems = self.blocked("register-conflicting-alias")
        self.assertTrue(any("N000001" in p and "N100300" in p for p in problems))

    def test_a_scoped_alias_accepted_for_two_people_in_one_record_blocks_publication(self):
        self.add_to_register(identity("N100300", "Hishām ibn Ḥassān", scoped=[(["Hishām"], ["BKA-1"])]) +
                             identity("N100301", "Hishām al-Dastuwāʾī", scoped=[(["Hishām"], ["BKA-1"])]))
        self.blocked("register-conflicting-scoped-alias")

    def test_one_id_for_two_people_blocks_publication(self):
        self.add_to_register(identity("N000001", "Hishām ibn Ḥassān"))
        self.blocked("register-duplicate-id")

    def test_conflicting_accepted_mappings_block_publication(self):
        self.add_to_register(identity("N100300", "Hishām ibn Ḥassān") +
                             '[[mapping]]\nrecord = "BKA-1"\nposition = 2\nid = "N000001"\nevidence = "Test A."\n\n'
                             '[[mapping]]\nrecord = "BKA-1"\nposition = 2\nid = "N100300"\nevidence = "Test B."\n')
        self.blocked("mapping-conflict")

    def test_dangling_references_block_publication(self):
        cases = {
            "mapping-dangling-id": '[[mapping]]\nrecord = "BKA-1"\nposition = 2\nid = "N999999"\nevidence = "Test."\n',
            "mapping-dangling-record": '[[mapping]]\nrecord = "NOPE-1"\nposition = 2\nid = "N000001"\nevidence = "Test."\n',
            "mapping-dangling-target": '[[mapping]]\nrecord = "BKA-1"\nposition = 9\nid = "N000001"\nevidence = "Test."\n',
            "distinct-dangling-id": '[[distinct]]\nids = ["N000001", "N999999"]\nevidence = "Test."\n',
            "possible-duplicate-dangling-id": '[[possible_duplicate]]\nids = ["N000001", "N999999"]\nnote = "Test."\n',
        }
        original = (self.col.config / "narrator_identities.toml").read_text(encoding="utf-8")
        for code, stanza in cases.items():
            with self.subTest(code=code):
                self.col.register(original + stanza)
                self.blocked(code)

    def test_an_unknown_id_written_in_a_narration_blocks_publication(self):
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hishām (N999999)", URWA, AISHA)])
        self.blocked("explicit-id-dangling")

    def test_a_mapping_is_reported_when_its_route_is_edited_away(self):
        self.add_to_register('[[mapping]]\nrecord = "BKA-1"\nposition = 2\nform = "Hishām ibn ʿUrwa"\nid = "N000001"\n'
                             'evidence = "Test."\n')
        self.assertEqual(self.col.problems(), [])
        # The route is edited: position 2 is now somebody else, so the mapping points at nothing.
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, ZUHRI, URWA, AISHA)])
        self.blocked("mapping-dangling-target")

    def test_an_unparsable_register_blocks_publication(self):
        (self.col.config / "narrator_identities.toml").write_text("[[identity]\nid = ", encoding="utf-8")
        self.assertTrue(any("config-invalid" in p for p in self.col.problems()))


class TestEvidenceAndStatus(IdentityCase):
    def test_an_accepted_alias_without_evidence_is_not_applied(self):
        path = self.col.config / "narrator_identities.toml"
        self.col.register(path.read_text(encoding="utf-8") +
                          identity("N100300", "Hishām ibn Ḥassān", evidence="…") +
                          identity("N100301", "Qatāda ibn Diʿāma", evidence=None, extra="name_is_alias = false",
                                   scoped=[(["Qatāda"], ["BKA-1"], "accepted", "TODO")]))
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Hishām ibn Ḥassān", "Qatāda", AISHA)])
        d = self.col.build()                      # unfinished research never blocks the build
        self.assertEqual([m["id"] for m in route(d, "BKA-1#r1")["m"]], [IDS[MUSLIM], None, None, IDS[AISHA]])
        self.assertFalse(narrator(d, "N100300")["occurs"])
        codes = [i.get("code") for i in review_items(d, "identity")]
        self.assertEqual(codes.count("register-no-evidence"), 2)
        # Both are still offered as candidates for the mentions they would have resolved.
        cands = {u["form"]: [c["id"] for c in u["candidates"]] for u in tab(d)["unresolved"]}
        self.assertEqual(cands, {"Hishām ibn Ḥassān": ["N100300"], "Qatāda": ["N100301"]})

    def test_a_proposed_identity_is_a_candidate_and_is_not_counted(self):
        path = self.col.config / "narrator_identities.toml"
        self.col.register(path.read_text(encoding="utf-8") + identity("N100300", "Hishām ibn Ḥassān", status="proposed"))
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Hishām ibn Ḥassān", URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(tab(d)["metrics"]["narrators"], 3)
        self.assertEqual(tab(d)["unresolved"][0]["candidates"][0]["id"], "N100300")
        self.assertTrue(any("N100300" in i["ids"] for i in review_items(d, "identity")))

    def test_a_retired_id_keeps_pointing_at_the_surviving_person(self):
        path = self.col.config / "narrator_identities.toml"
        text = path.read_text(encoding="utf-8").replace(
            identity("N000001", HISHAM, ["Hishām ibn ʿUrwa ibn al-Zubayr", "Hisham ibn Urwa"]),
            identity("N000001", HISHAM, ["Hishām ibn ʿUrwa ibn al-Zubayr", "Hisham ibn Urwa"],
                     extra='former_ids = ["N100777"]'))
        self.col.register(text)
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, "Hishām (N100777)", URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(route(d, "BKA-1#r1")["m"][1]["id"], "N000001")
        self.assertEqual(narrator(d, "N000001")["identity"]["former_ids"], ["N100777"])

    def test_candidate_duplicates_are_listed_and_never_merged(self):
        path = self.col.config / "narrator_identities.toml"
        self.col.register(path.read_text(encoding="utf-8") + identity("N100300", "Hisham ibn Urwah al-Madani") +
                          '[[possible_duplicate]]\nids = ["N000001", "N100300"]\nnote = "Possibly the same man."\n')
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, HISHAM, URWA, AISHA)])
        self.col.add_record("book-a", "BKA-2", [chain(MUSLIM, "Hisham ibn Urwah al-Madani", URWA, AISHA)])
        d = self.col.build()
        self.assertEqual(narrator(d, "N000001")["n_mentions"], 1)
        self.assertEqual(narrator(d, "N100300")["n_mentions"], 1)
        self.assertTrue(any({"N000001", "N100300"} == set(i["ids"]) for i in review_items(d, "duplicates")))


class TestRepeatedOccurrences(IdentityCase):
    def test_a_narrator_named_twice_in_one_route_keeps_both_places_and_counts_once(self):
        self.col.add_record("book-a", "BKA-1", [chain(MUSLIM, URWA, ZUHRI, URWA, AISHA)])
        d = self.col.build()
        r = route(d, "BKA-1#r1")
        self.assertEqual([m["id"] for m in r["m"]], [IDS[MUSLIM], IDS[URWA], IDS[ZUHRI], IDS[URWA], IDS[AISHA]])
        self.assertEqual(r["repeated"], {IDS[URWA]: [1, 3]})
        urwa = narrator(d, IDS[URWA])
        self.assertEqual((urwa["n_mentions"], urwa["n_routes"], urwa["n_records"]), (2, 1, 1))
        self.assertEqual(urwa["levels"], [1, 3])
        self.assertEqual(sum(1 for n in tab(d)["narrators"] if n["id"] == IDS[URWA]), 1)


if __name__ == "__main__":
    unittest.main()
