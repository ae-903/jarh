"""Parser and name-normalisation unit tests."""

import unittest

import helpers  # noqa: F401  (sets up sys.path)
from isnad_dashboard.flows import classify_element, expand_flow_line
from isnad_dashboard.records import parse_record
from isnad_dashboard.text import (loose_key, name_specificity, profile_compatible, strict_key)
from helpers import record_text


class TestNames(unittest.TestCase):
    def test_orthographic_variants_share_a_strict_key(self):
        self.assertEqual(strict_key("Hishām ibn ʿUrwah"), strict_key("Hishām ibn ʿUrwa"))
        self.assertEqual(strict_key("Yaḥyā b. Saʿīd"), strict_key("Yaḥyā ibn Saʿīd"))
        self.assertEqual(strict_key("Jaʿfar"), strict_key("Ja'far"))

    def test_diacritics_are_kept_in_strict_keys(self):
        # Ḥāmid and Ḥamīd are different names; only the loose key conflates them.
        self.assertNotEqual(strict_key("Ḥāmid"), strict_key("Ḥamīd"))
        self.assertEqual(loose_key("Ḥāmid"), loose_key("Ḥamīd"))

    def test_specificity(self):
        self.assertEqual(name_specificity("Hishām ibn ʿUrwa"), "specific")
        self.assertEqual(name_specificity("Maʿmar"), "short")
        self.assertEqual(name_specificity("Abū Muʿāwiya"), "short")
        self.assertEqual(name_specificity("al-Zuhrī"), "short")
        self.assertEqual(name_specificity("Muḥammad ibn ʿAmr"), "common")

    def test_structural_compatibility(self):
        self.assertTrue(profile_compatible("Abū Usāma", "Abū Usāma Ḥammād ibn Usāma"))
        self.assertFalse(profile_compatible("Abū Usāma", "al-Ḥārith ibn Abī Usāma"))
        self.assertFalse(profile_compatible("Yaḥyā ibn Saʿīd al-Umawī", "Saʿīd ibn Yaḥyā ibn Saʿīd al-Umawī"))
        self.assertFalse(profile_compatible("Ibrāhīm", "Isḥāq ibn Ibrāhīm"))
        self.assertTrue(profile_compatible("al-Zuhrī", "Muḥammad ibn Shihāb al-Zuhrī"))


class TestFlowGrammar(unittest.TestCase):
    def test_simple_order_is_preserved(self):
        routes = expand_flow_line("A1 ibn X → B1 ibn Y → C1 ibn Z")
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0].elements, ["A1 ibn X", "B1 ibn Y", "C1 ibn Z"])

    def test_arabic_arrows(self):
        routes = expand_flow_line("أبو داود ← موسى بن إسماعيل ← حماد")
        self.assertEqual(routes[0].elements, ["أبو داود", "موسى بن إسماعيل", "حماد"])

    def test_prose_coupling(self):
        routes = expand_flow_line("Ibn ʿAsākir → Abū Salama [ibn ʿAbd al-Raḥmān] and Yaḥyā ibn Ḥāṭib → ʿĀʾisha")
        self.assertEqual(len(routes), 2)
        el = classify_element(routes[0].elements[1])
        self.assertEqual(el.name, "Abū Salama")
        self.assertEqual(el.expanded, "Abū Salama ibn ʿAbd al-Raḥmān")

    def test_descriptions_are_not_split(self):
        routes = expand_flow_line("X → reported conversation involving A and B")
        self.assertEqual(len(routes), 1)
        self.assertEqual(classify_element(routes[0].elements[1]).kind, "descriptor")

    def test_element_kinds(self):
        self.assertEqual(classify_element("[Unspecified upper chain]").kind, "gap")
        self.assertEqual(classify_element("[cited source; upper chain not reproduced]").kind, "gap")
        self.assertEqual(classify_element("Unnamed man of Quraysh").kind, "anonymous")
        self.assertEqual(classify_element("His paternal uncle").kind, "anonymous")
        cited = classify_element("Ibn Kathīr (citation)")
        self.assertTrue(cited.citation)
        self.assertEqual(cited.name, "Ibn Kathīr")
        alias = classify_element("Abū Kurayb (Muḥammad ibn al-ʿAlāʾ)")
        self.assertEqual(alias.aliases, ["Muḥammad ibn al-ʿAlāʾ"])
        note = classify_element("ʿUrwa (his father)")
        self.assertEqual((note.name, note.notes), ("ʿUrwa", ["his father"]))


class TestRecordParsing(unittest.TestCase):
    def test_id_and_routes(self):
        text = record_text("TST-5", ["Comp ibn Ali → Hishām ibn ʿUrwa → ʿUrwa ibn al-Zubayr"],
                           arabic_flows=["كومب ← هشام بن عروة ← عروة بن الزبير"],
                           chain_lists=[["Hishām ibn ʿUrwa (هشام بن عروة)", "ʿUrwa ibn al-Zubayr (عروة بن الزبير)"]])
        rec = parse_record(text, "narrations/x/TST-5.md", "x", "TST-5")
        self.assertEqual(rec.narration_id, "TST-5")
        self.assertEqual(rec.id_prefix, "TST")
        self.assertEqual(len(rec.routes), 1)
        route = rec.routes[0]
        self.assertEqual(route.boundary, 1)
        self.assertEqual([m.arabic for m in route.mentions], ["كومب", "هشام بن عروة", "عروة بن الزبير"])
        self.assertEqual(route.mentions[0].role, "compiler-side")

    def test_mismatched_id_is_reported(self):
        rec = parse_record(record_text("TST-5", ["A1 ibn X → B1 ibn Y"]), "narrations/x/TST-6.md", "x", "TST-6")
        self.assertIn("id-filename-mismatch", {i["code"] for i in rec.issues})

    def test_missing_flow_is_reported(self):
        rec = parse_record("# Title\n\n**Narration ID:** TST-1\n\n## Matn\n\ntext\n", "narrations/x/TST-1.md", "x", "TST-1")
        self.assertEqual(rec.routes, [])
        self.assertIn("missing-flow-section", {i["code"] for i in rec.issues})

    def test_borrowed_chain_is_flagged(self):
        text = record_text("LTR-1", ["A1 ibn X → B1 ibn Y → C1 ibn Z"],
                           flow_notes=["The following chain is from the corresponding narration in Book (ORG-12)."])
        rec = parse_record(text, "narrations/x/LTR-1.md", "x", "LTR-1")
        self.assertIn("borrowed-chain", rec.routes[0].flags)
        self.assertEqual(rec.routes[0].borrowed_from, ["ORG-12"])


if __name__ == "__main__":
    unittest.main()
