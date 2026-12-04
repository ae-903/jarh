"""Ṭabaqa classifications: a generation is only ever a quoted statement of the named scheme."""

import unittest

from helpers import SCRIPTS  # noqa: F401  (puts the pipeline on the import path)
from isnad_dashboard.schemes import bracket_ordinals, is_companion_wording, ordinal_in, sub_rank
from tabaqat_fixtures import (AISHA, AMASH, HISHAM, IDS, MUAWIYA, MUSLIM, SCHEME, URWA, YAHYA, ZUHRI, assertion, chain,
                              collection, lookup, narrator, review_items, tab)


class TestWording(unittest.TestCase):
    def test_the_generation_named_by_the_arabic_wording(self):
        cases = {"من الأولى": 1, "من الثانية": 2, "من الثالثة": 3, "من الرابعة": 4, "من الخامسة": 5, "من السادسة": 6,
                 "من السابعة": 7, "من الثامنة": 8, "من كبار التاسعة": 9, "من العاشرة": 10, "من الحادية عشرة": 11,
                 "من الثانية عشرة": 12, "من صغار الثانية عشر": 12, "من الثالثه": 3, "مِنَ الخَامِسَةِ": 5}
        for phrase, n in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(ordinal_in(phrase), n)

    def test_the_twelfth_is_not_read_as_the_second(self):
        self.assertEqual(ordinal_in("من الثانية عشرة"), 12)
        self.assertEqual(ordinal_in("من الحادية عشرة"), 11)

    def test_words_that_only_resemble_an_ordinal_name_no_generation(self):
        for phrase in ["من الأولين", "ثقة ثبت", "مات سنة ست وأربعين", "له صحبة", ""]:
            with self.subTest(phrase=phrase):
                self.assertIsNone(ordinal_in(phrase))

    def test_the_qualifier_within_a_generation(self):
        self.assertEqual(sub_rank("من كبار التاسعة"), "senior (kibār)")
        self.assertEqual(sub_rank("من صغار الخامسة"), "junior (ṣighār)")
        self.assertEqual(sub_rank("من الثانية مخضرم"), "mukhaḍram")
        self.assertIsNone(sub_rank("من الخامسة"))
        # «كبار» elsewhere in the wording is not a qualifier of the generation.
        self.assertIsNone(sub_rank("من كبار العلماء من الخامسة"))

    def test_a_second_reading_printed_in_brackets(self):
        self.assertEqual(bracket_ordinals("ثقة من الرابعة [الثالثة] مات سنة ست", "من الرابعة"), [3])
        self.assertEqual(bracket_ordinals("ثقة من الثالثة مات [قبل المائة] سنة أربع", "من الثالثة"), [])
        self.assertEqual(bracket_ordinals("ثقة [من الرابعة] مات سنة ست", ""), [4])

    def test_companion_wording(self):
        self.assertTrue(is_companion_wording("صحابي مشهور"))
        self.assertTrue(is_companion_wording("أم المؤمنين"))
        self.assertFalse(is_companion_wording("ثقة فقيه"))


SECOND_SCHEME = """
[[scheme]]
id = "second"
title = "A second test scheme"
companions = 1

[[scheme.tabaqa]]
n = 1
label = "Second scheme, first"

[[scheme.tabaqa]]
n = 2
label = "Second scheme, second"

"""


def in_second_scheme(narrator_id: str, tabaqa: int, phrase: str, status: str = "accepted", extra: str = "") -> str:
    text = assertion(narrator_id, tabaqa, phrase, status=status, extra=extra)
    return text.replace('scheme = "taqrib"', 'scheme = "second"')


class SchemeCase(unittest.TestCase):
    def build(self, assertions: str = "", flows=None):
        col = collection(assertions=assertions)
        self.addCleanup(col.cleanup)
        for i, flow in enumerate(flows or [chain(MUSLIM, YAHYA, MUAWIYA, HISHAM, URWA, AISHA)], 1):
            col.add_record("book-a", f"BKA-{i}", [flow])
        return col

    def blocking(self, col) -> list[str]:
        return [i["code"] for i in col.generate()["quality.json"]["blocking"]]


class TestAssertions(SchemeCase):
    def test_an_accepted_quoted_assertion_assigns_the_generation_with_its_evidence(self):
        d = self.build(assertion(IDS[MUAWIYA], 9, "من كبار التاسعة", entry="5841", page="475")).build()
        n = narrator(d, IDS[MUAWIYA])
        self.assertEqual((n["tabaqa"], n["state"], n["sub_rank"]), (9, "assigned", "senior (kibār)"))
        a = n["assertions"][0]
        self.assertEqual((a["status"], a["entry"], a["page"], a["phrase"]), ("accepted", "5841", "475", "من كبار التاسعة"))
        self.assertIn(a["phrase"], a["quote"])
        self.assertTrue(a["url"])
        row = next(t for t in tab(d)["scheme"]["tabaqat"] if t["n"] == 9)
        self.assertEqual(row["narrators"], 1)

    def test_nothing_is_classified_without_an_assertion(self):
        d = self.build().build()
        m = tab(d)["metrics"]
        self.assertEqual((m["assigned"], m["awaiting_classification"], m["narrators"]), (0, 6, 6))
        self.assertTrue(all(n["tabaqa"] is None for n in tab(d)["narrators"]))
        self.assertTrue(all(t["narrators"] == 0 for t in tab(d)["scheme"]["tabaqat"]))

    def test_an_accepted_assertion_without_a_quotation_is_refused(self):
        col = self.build(assertion(IDS[HISHAM], 5, "من الخامسة", quote=""))
        self.assertIn("assertion-unsourced", self.blocking(col))
        self.assertIsNone(narrator(col.generate(), IDS[HISHAM])["tabaqa"])

    def test_an_accepted_assertion_without_entry_or_page_is_refused(self):
        col = self.build(assertion(IDS[HISHAM], 5, "من الخامسة", entry="", page=""))
        self.assertIn("assertion-unsourced", self.blocking(col))

    def test_the_wording_must_occur_in_the_quotation_and_name_the_generation(self):
        absent = self.build(assertion(IDS[HISHAM], 5, "من الخامسة", quote="هشام بن عروة ثقة فقيه"))
        self.assertIn("assertion-unsourced", self.blocking(absent))
        wrong = self.build(assertion(IDS[HISHAM], 6, "من الخامسة"))
        self.assertIn("assertion-unsourced", self.blocking(wrong))

    def test_a_generation_outside_the_scheme_is_refused(self):
        col = self.build(assertion(IDS[HISHAM], 13, "من الخامسة"))
        self.assertIn("assertion-bad-tabaqa", self.blocking(col))

    def test_an_assertion_for_an_unknown_narrator_is_refused(self):
        col = self.build(assertion("N999999", 5, "من الخامسة"))
        self.assertIn("assertion-dangling-id", self.blocking(col))

    def test_two_accepted_generations_for_one_narrator_block_publication(self):
        col = self.build(assertion(IDS[HISHAM], 5, "من الخامسة") + assertion(IDS[HISHAM], 6, "من السادسة"))
        self.assertIn("assertion-conflict", self.blocking(col))
        self.assertTrue(col.problems())

    def test_a_proposed_assertion_is_shown_but_does_not_assign(self):
        d = self.build(assertion(IDS[YAHYA], 10, "من العاشرة", status="proposed")).build()
        n = narrator(d, IDS[YAHYA])
        self.assertEqual((n["tabaqa"], n["tabaqa_proposed"], n["state"]), (None, 10, "proposed"))
        m = tab(d)["metrics"]
        self.assertEqual((m["assigned"], m["states"]["proposed"]), (0, 1))
        self.assertTrue(any(IDS[YAHYA] in i["ids"] for i in review_items(d, "classification")))

    def test_an_incomplete_proposed_assertion_is_a_review_item_not_an_error(self):
        col = self.build(assertion(IDS[YAHYA], 10, "من العاشرة", status="proposed", quote=""))
        self.assertEqual(col.problems(), [])
        codes = [i["code"] for i in col.generate()["quality.json"]["issues"]]
        self.assertIn("assertion-unsourced", codes)

    def test_two_readings_of_one_entry_are_disputed_until_settled(self):
        quote = "ثقة فصيح من الرابعة [الثالثة] مات سنة ست وثلاثين"
        both = (assertion(IDS[ZUHRI], 4, "من الرابعة", status="disputed", quote=quote) +
                assertion(IDS[ZUHRI], 3, "الثالثة", status="disputed", quote=quote))
        d = self.build(both, [chain(MUSLIM, ZUHRI, URWA, AISHA)]).build()
        n = narrator(d, IDS[ZUHRI])
        self.assertEqual((n["tabaqa"], n["state"]), (None, "disputed"))
        self.assertEqual(sorted(a["tabaqa"] for a in n["assertions"]), [3, 4])
        self.assertTrue(any(i.get("state") == "disputed" for i in review_items(d, "conflicts")))

    def test_a_bracketed_second_reading_must_be_recorded(self):
        quote = "ثقة فصيح من الرابعة [الثالثة] مات سنة ست وثلاثين"
        col = self.build(assertion(IDS[ZUHRI], 4, "من الرابعة", quote=quote), [chain(MUSLIM, ZUHRI, URWA, AISHA)])
        codes = [i["code"] for i in col.generate()["quality.json"]["issues"]]
        self.assertIn("assertion-variant-reading", codes)

    def test_a_rejected_assertion_is_kept_for_the_record_and_not_used(self):
        both = assertion(IDS[HISHAM], 5, "من الخامسة") + assertion(IDS[HISHAM], 6, "من السادسة", status="rejected")
        d = self.build(both).build()
        self.assertEqual(narrator(d, IDS[HISHAM])["tabaqa"], 5)

    def test_a_companion_is_placed_by_the_schemes_definition_only_with_companion_wording(self):
        ok = self.build(assertion(IDS[AISHA], 1, "أم المؤمنين", basis="definition", quote="عائشة بنت أبي بكر أم المؤمنين"))
        d = ok.build()
        self.assertEqual(narrator(d, IDS[AISHA])["tabaqa"], 1)
        self.assertEqual(narrator(d, IDS[AISHA])["assertions"][0]["basis"], "definition")
        not_first = self.build(assertion(IDS[HISHAM], 5, "أم المؤمنين", basis="definition", quote="فلانة أم المؤمنين"))
        self.assertIn("assertion-unsourced", self.blocking(not_first))
        no_wording = self.build(assertion(IDS[HISHAM], 1, "ثقة فقيه", basis="definition", quote="هشام ثقة فقيه"))
        self.assertIn("assertion-unsourced", self.blocking(no_wording))


class TestLookupsAndCounts(SchemeCase):
    def test_every_identified_narrator_has_exactly_one_classification_state(self):
        text = (assertion(IDS[MUAWIYA], 9, "من كبار التاسعة") + assertion(IDS[YAHYA], 10, "من العاشرة", status="proposed") +
                lookup(IDS[MUSLIM], "no-statement", 'entry = "6623"\nquote = "مسلم بن الحجاج ثقة حافظ"') +
                lookup(IDS[URWA], "no-entry") +
                lookup(IDS[HISHAM], "ambiguous", '[[lookup.candidate]]\nentry = "1"\nquote = "هشام الأول من الخامسة"\n'
                                                 '[[lookup.candidate]]\nentry = "2"\nquote = "هشام الثاني من السادسة"'))
        d = self.build(text).build()
        states = {n["id"]: n["state"] for n in tab(d)["narrators"] if n["occurs"]}
        self.assertEqual(states, {IDS[MUAWIYA]: "assigned", IDS[YAHYA]: "proposed", IDS[MUSLIM]: "no-statement",
                                  IDS[URWA]: "no-entry", IDS[HISHAM]: "ambiguous", IDS[AISHA]: "awaiting"})
        m = tab(d)["metrics"]
        self.assertEqual(m["assigned"], 1)
        self.assertEqual(m["awaiting_classification"], 3)          # proposed + ambiguous + nothing recorded
        self.assertEqual(m["no_generation_in_source"], 2)          # no-statement + no-entry
        self.assertEqual(m["assigned"] + m["awaiting_classification"] + m["no_generation_in_source"], m["narrators"])
        self.assertEqual(sum(m["states"].values()), m["narrators"])
        self.assertEqual(sum(t["narrators"] for t in tab(d)["scheme"]["tabaqat"]), m["assigned"])
        self.assertEqual(len(narrator(d, IDS[HISHAM])["lookups"][0]["candidates"]), 2)

    def test_a_lookup_for_an_unknown_narrator_is_refused(self):
        col = self.build(lookup("N999999", "no-entry"))
        self.assertIn("lookup-dangling-id", self.blocking(col))

    def test_an_anchor_that_is_not_in_the_register_blocks_publication(self):
        col = self.build()
        col.tabaqat(SCHEME.replace('anchor = "N100001"', 'anchor = "N999999"'))
        self.assertIn("anchor-dangling-id", self.blocking(col))

    def test_a_generation_says_nothing_about_another_narrators_generation(self):
        # Only the quoted narrator is classified: his teacher and student stay unclassified.
        d = self.build(assertion(IDS[HISHAM], 5, "من الخامسة")).build()
        self.assertEqual([n["id"] for n in tab(d)["narrators"] if n["tabaqa"] is not None], [IDS[HISHAM]])

    def test_incomplete_research_never_blocks_publication(self):
        col = self.build(lookup(IDS[AMASH], "no-entry"))
        self.assertEqual(col.problems(), [])
        d = col.build()
        self.assertEqual(d["tabaqat_review.json"]["blocking"], [])
        self.assertTrue(review_items(d, "classification"), "unclassified narrators are listed for review")


class TestSeveralSchemes(SchemeCase):
    """Only the scheme marked as default fills the dashboard; another scheme is kept under its own name."""

    def test_a_second_scheme_never_stands_in_for_the_scheme_shown(self):
        # Hishām is in generation 5 of the scheme shown and in generation 2 of another scheme.
        both = SECOND_SCHEME + assertion(IDS[HISHAM], 5, "من الخامسة") + in_second_scheme(IDS[HISHAM], 2, "من الثانية")
        col = self.build(both)
        self.assertEqual(col.problems(), [], "different schemes do not contradict each other")
        d = col.build()
        n = narrator(d, IDS[HISHAM])
        self.assertEqual((n["tabaqa"], n["state"]), (5, "assigned"))
        self.assertEqual(sorted((a["scheme"], a["tabaqa"]) for a in n["assertions"]), [("second", 2), ("taqrib", 5)])
        rows = {t["n"]: t["narrators"] for t in tab(d)["scheme"]["tabaqat"]}
        self.assertEqual((rows[5], rows[2]), (1, 0), "the other scheme's number fills no row of the scheme shown")
        other = tab(d)["other_schemes"]
        self.assertEqual([(x["id"], x["title"]) for x in other], [("second", "A second test scheme")])
        self.assertEqual([t["label"] for t in other[0]["tabaqat"]], ["Second scheme, first", "Second scheme, second"])

    def test_a_statement_of_another_scheme_alone_assigns_nothing(self):
        d = self.build(SECOND_SCHEME + in_second_scheme(IDS[YAHYA], 2, "من الثانية")).build()
        n = narrator(d, IDS[YAHYA])
        self.assertEqual((n["tabaqa"], n["tabaqa_proposed"], n["state"]), (None, None, "awaiting"))
        self.assertEqual(tab(d)["metrics"]["assigned"], 0)
        item = next(i for i in review_items(d, "classification") if i["ids"] == [IDS[YAHYA]])
        self.assertEqual(item["state"], "awaiting")

    def test_the_review_queue_reports_the_proposal_of_the_scheme_shown(self):
        both = (SECOND_SCHEME
                + in_second_scheme(IDS[YAHYA], 2, "من الثانية", status="proposed", extra='note = "note of the second scheme"')
                + assertion(IDS[YAHYA], 10, "من العاشرة", status="proposed", extra='note = "note of the scheme shown"'))
        d = self.build(both).build()
        self.assertEqual(narrator(d, IDS[YAHYA])["tabaqa_proposed"], 10)
        item = next(i for i in review_items(d, "classification") if i["ids"] == [IDS[YAHYA]])
        self.assertIn("proposed ṭabaqa 10", item["title"])
        self.assertEqual(item["detail"], "note of the scheme shown")


if __name__ == "__main__":
    unittest.main()
