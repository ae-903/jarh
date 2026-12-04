"""Transmission levels: a distance from ʿĀʾisha inside one recorded route, never across routes."""

import unittest

from tabaqat_fixtures import (AISHA, ALI, AMASH, ASWAD, HISHAM, IBRAHIM, IDS, MUAWIYA, MUSLIM, URWA, YAHYA, ZUHRI,
                              assertion, chain, collection, levels, narrator, review_items, route, tab)

VIA_HISHAM = chain(MUSLIM, YAHYA, MUAWIYA, HISHAM, URWA, AISHA)
VIA_AMASH = chain(MUSLIM, YAHYA, MUAWIYA, AMASH, IBRAHIM, ASWAD, AISHA)


class LevelCase(unittest.TestCase):
    def build(self, *flows, assertions: str = "", **records):
        """Each positional flow is one single-route record BKA-1, BKA-2, …"""
        col = collection(assertions=assertions)
        self.addCleanup(col.cleanup)
        for i, flow in enumerate(flows, 1):
            col.add_record("book-a", f"BKA-{i}", flow if isinstance(flow, list) else [flow])
        self.col = col
        return col.build()


class TestLevelsInOneRoute(LevelCase):
    def test_the_anchor_is_level_zero_and_each_transmitter_is_one_step(self):
        d = self.build(VIA_HISHAM)
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, "5"), (YAHYA, "4"), (MUAWIYA, "3"), (HISHAM, "2"), (URWA, "1"),
                                                (AISHA, "0")])
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["anchored"], r["anchor_pos"], r["note"]), ("exact", True, 5, ""))
        self.assertTrue(narrator(d, IDS[AISHA])["is_anchor"])
        self.assertEqual(tab(d)["anchor"]["id"], IDS[AISHA])
        self.assertEqual(tab(d)["metrics"]["max_level"], 5)

    def test_one_narrator_stands_at_different_levels_in_different_routes(self):
        d = self.build(VIA_HISHAM, VIA_AMASH)
        self.assertEqual(dict(levels(d, "BKA-1#r1"))[MUAWIYA], "3")
        self.assertEqual(dict(levels(d, "BKA-2#r1"))[MUAWIYA], "4")
        n = narrator(d, IDS[MUAWIYA])
        self.assertEqual((n["levels"], n["lv"]), ([3, 4], {"3": 1, "4": 1}))
        self.assertEqual((n["n_routes"], n["n_mentions"]), (2, 2))
        self.assertEqual(sum(1 for x in tab(d)["narrators"] if x["id"] == IDS[MUAWIYA]), 1, "one person, two levels")

    def test_a_level_is_never_a_shortest_path_over_the_collection(self):
        # The collection contains a shorter way from Muslim to ʿĀʾisha; the longer route keeps its own count.
        d = self.build(VIA_HISHAM, VIA_AMASH, chain(MUSLIM, ALI, URWA, AISHA))
        self.assertEqual([dict(levels(d, f"BKA-{i}#r1"))[MUSLIM] for i in (1, 2, 3)], ["5", "6", "3"])
        self.assertEqual(narrator(d, IDS[MUSLIM])["levels"], [3, 5, 6])
        self.assertEqual(dict(levels(d, "BKA-2#r1"))[YAHYA], "5")
        self.assertEqual(narrator(d, IDS[YAHYA])["lv"], {"4": 1, "5": 1})

    def test_two_routes_of_one_record_are_levelled_separately(self):
        d = self.build([chain(MUSLIM, ALI, HISHAM, URWA, AISHA), VIA_AMASH])
        self.assertEqual(dict(levels(d, "BKA-1#r1"))[MUSLIM], "4")
        self.assertEqual(dict(levels(d, "BKA-1#r2"))[MUSLIM], "6")
        self.assertEqual(tab(d)["metrics"]["records"], 1)
        self.assertEqual(tab(d)["metrics"]["routes"], 2)

    def test_a_generation_and_a_level_are_independent_values(self):
        d = self.build(VIA_HISHAM, VIA_AMASH, assertions=assertion(IDS[MUAWIYA], 9, "من كبار التاسعة"))
        n = narrator(d, IDS[MUAWIYA])
        self.assertEqual((n["tabaqa"], n["levels"]), (9, [3, 4]))


class TestRoutesThatDoNotReachTheAnchor(LevelCase):
    def test_the_anchor_is_never_supplied_where_the_route_does_not_record_her(self):
        d = self.build(chain(MUSLIM, ALI, HISHAM, URWA))
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["anchored"], r["anchor_pos"]), ("unanchored", False, None))
        self.assertEqual([m["n"] for m in r["m"]], [MUSLIM, ALI, HISHAM, URWA], "no position is added to the route")
        self.assertNotIn(IDS[AISHA], [m["id"] for m in r["m"]])
        self.assertTrue(all(m["ls"] == "unanchored" and m["lv"] is None and m["min"] is None for m in r["m"]))
        self.assertIn("she is not supplied", r["note"])
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, "-"), (ALI, "-"), (HISHAM, "-"), (URWA, "-")])
        # She has no occurrence at all in this collection and is not counted among its people.
        self.assertFalse(narrator(d, IDS[AISHA])["occurs"])
        self.assertEqual(tab(d)["metrics"]["narrators"], 4)
        u = narrator(d, IDS[URWA])
        self.assertEqual((u["levels"], u["lv_none"], u["teachers"]), ([], {"unanchored": 1}, []))

    def test_an_unanchored_route_does_not_borrow_levels_from_a_parallel_route(self):
        d = self.build(chain(MUSLIM, ALI, HISHAM, URWA), chain(MUSLIM, ALI, HISHAM, URWA, AISHA))
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, "-"), (ALI, "-"), (HISHAM, "-"), (URWA, "-")])
        self.assertEqual(levels(d, "BKA-2#r1")[-2:], [(URWA, "1"), (AISHA, "0")])
        h = narrator(d, IDS[HISHAM])
        self.assertEqual((h["levels"], h["lv"], h["lv_none"]), ([2], {"2": 1}, {"unanchored": 1}))
        self.assertEqual(tab(d)["metrics"]["routes_by_status"], {"exact": 1, "partial": 0, "unanchored": 1})

    def test_a_route_ending_at_an_unresolved_name_is_not_assumed_to_end_at_her(self):
        d = self.build(chain(MUSLIM, ALI, HISHAM, "ʿĀʾisha al-Majhūla"))
        r = route(d, "BKA-1#r1")
        self.assertEqual(r["status"], "unanchored")
        self.assertIn("does not resolve", r["note"])

    def test_a_route_that_continues_beyond_her_is_counted_from_her(self):
        d = self.build(chain(MUSLIM, ALI, HISHAM, URWA, AISHA, "the Messenger of God"))
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["anchor_pos"]), ("exact", 4))
        self.assertEqual(levels(d, "BKA-1#r1")[:5], [(MUSLIM, "4"), (ALI, "3"), (HISHAM, "2"), (URWA, "1"), (AISHA, "0")])
        self.assertEqual(r["m"][5]["ls"], "placeholder")
        self.assertIn("continues beyond her", r["note"])
        self.assertNotIn("not supplied", r["note"])


class TestIncompleteRoutes(LevelCase):
    def test_an_omission_of_unknown_length_leaves_only_lower_bounds_beyond_it(self):
        d = self.build(chain(MUSLIM, ALI, "[one or more narrators omitted]", URWA, AISHA))
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, ">=3"), (ALI, ">=2"), ("one or more narrators omitted", "-"),
                                                (URWA, "1"), (AISHA, "0")])
        r = route(d, "BKA-1#r1")
        self.assertEqual(r["status"], "partial")
        self.assertEqual([m["ls"] for m in r["m"]], ["beyond-gap", "beyond-gap", "placeholder", "exact", "anchor"])
        self.assertEqual(r["m"][2]["k"], "gap")
        a = narrator(d, IDS[ALI])
        self.assertEqual((a["levels"], a["lv"], a["lv_min"]), ([], {}, {"2": 1}), "a lower bound is not an exact level")
        self.assertEqual(a["teachers"], [], "no teacher is asserted across the omission")
        self.assertEqual(narrator(d, IDS[URWA])["students"], [])
        self.assertTrue(any("BKA-1#r1" in i["routes"] for i in review_items(d, "routes")), "listed for review")

    def test_a_single_unnamed_transmitter_is_one_step_not_an_omission(self):
        d = self.build(chain(MUSLIM, ALI, "a man from Quraysh", URWA, AISHA))
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, "4"), (ALI, "3"), ("a man from Quraysh", "2"), (URWA, "1"),
                                                (AISHA, "0")])
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["m"][2]["k"], r["m"][2]["id"]), ("exact", "anonymous", None))
        # The unnamed man is a position of the route, not a person of the register.
        m = tab(d)["metrics"]
        self.assertEqual((m["narrators"], m["mentions"]), (4, {"resolved": 4, "unresolved": 0, "placeholder": 1}))
        self.assertEqual(narrator(d, IDS[ALI])["teachers"], [], "ʿAlī's recorded teacher is the unnamed man, not ʿUrwa")

    def test_a_named_but_unidentified_transmitter_still_counts_one_step(self):
        d = self.build(chain(MUSLIM, ALI, "Fulān ibn Fulān al-Majhūl", URWA, AISHA))
        self.assertEqual(dict(levels(d, "BKA-1#r1"))[MUSLIM], "4")
        u = tab(d)["unresolved"]
        self.assertEqual([(x["form"], x["lv"], x["prev"], x["next"]) for x in u],
                         [("Fulān ibn Fulān al-Majhūl", 2, ALI, URWA)])
        self.assertEqual(tab(d)["metrics"]["narrators"], 4, "an unresolved mention is not a person")

    def test_a_citation_is_not_a_transmission(self):
        d = self.build(chain(MUSLIM + " (cites)", ALI, HISHAM, URWA, AISHA))
        r = route(d, "BKA-1#r1")
        self.assertEqual((r["status"], r["links"]), ("partial", ["~", ">", ">", ">"]))
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, "-"), (ALI, "3"), (HISHAM, "2"), (URWA, "1"), (AISHA, "0")])
        self.assertEqual((r["m"][0]["ls"], r["m"][0]["min"]), ("beyond-citation", None))
        m, a = narrator(d, IDS[MUSLIM]), narrator(d, IDS[ALI])
        self.assertEqual((m["teachers"], a["students"]), ([], []), "no teacher-student edge is inferred from a citation")
        self.assertEqual(m["cites"], [{"id": IDS[ALI], "records": ["BKA-1"]}])
        self.assertEqual(a["cited_by"], [{"id": IDS[MUSLIM], "records": ["BKA-1"]}])
        self.assertEqual((m["levels"], m["lv_none"]), ([], {"beyond-citation": 1}))

    def test_exact_levels_are_kept_between_the_anchor_and_the_first_problem(self):
        d = self.build(chain(MUSLIM, "[upper chain omitted]", HISHAM, URWA, AISHA))
        self.assertEqual(levels(d, "BKA-1#r1"), [(MUSLIM, ">=3"), ("upper chain omitted", "-"), (HISHAM, "2"), (URWA, "1"),
                                                (AISHA, "0")])


class TestBorrowedRoutes(LevelCase):
    def build_borrowed(self):
        col = collection()
        self.addCleanup(col.cleanup)
        col.add_record("book-a", "BKA-1", [VIA_HISHAM])
        col.add_record("book-b", "BKB-1", [VIA_HISHAM],
                       flow_notes=["The following chain is from the corresponding narration in Book A (BKA-1)."])
        return col.build()

    def test_a_reproduced_route_is_kept_labelled_and_is_not_independent_evidence(self):
        d = self.build_borrowed()
        r = route(d, "BKB-1#r1")
        self.assertEqual((r["borrowed"], r["independent"], r["borrowed_from"]), (True, False, ["BKA-1"]))
        self.assertIn("BKA-1", r["excluded"])
        self.assertEqual(levels(d, "BKB-1#r1"), levels(d, "BKA-1#r1"), "it is still displayed with its levels")
        m = tab(d)["metrics"]
        self.assertEqual((m["records"], m["routes"], m["routes_independent"], m["routes_borrowed"]), (2, 2, 1, 1))

    def test_a_reproduced_route_adds_no_occurrence_edge_or_record_to_a_narrator(self):
        d = self.build_borrowed()
        n = narrator(d, IDS[MUAWIYA])
        self.assertEqual((n["records"], n["borrowed_records"], n["n_routes"]), (["BKA-1"], ["BKB-1"], 1))
        self.assertEqual((n["lv"], n["lv_borrowed"]), ({"3": 1}, {"3": 1}))
        self.assertEqual(n["teachers"], [{"id": IDS[HISHAM], "n": 1, "records": ["BKA-1"]}])
        self.assertEqual(n["students"], [{"id": IDS[YAHYA], "n": 1, "records": ["BKA-1"]}])

    def test_a_narrator_known_only_from_a_reproduced_route_is_still_listed(self):
        col = collection()
        self.addCleanup(col.cleanup)
        col.add_record("book-a", "BKA-1", [chain(MUSLIM, ALI, HISHAM, URWA, AISHA)])
        col.add_record("book-b", "BKB-1", [chain(MUSLIM, YAHYA, ZUHRI, URWA, AISHA)],
                       flow_notes=["The following chain is from the corresponding narration in Book A (BKA-1)."])
        d = col.build()
        z = narrator(d, IDS[ZUHRI])
        self.assertTrue(z["occurs"])
        self.assertEqual((z["records"], z["borrowed_records"], z["lv"], z["lv_borrowed"]), ([], ["BKB-1"], {}, {"2": 1}))


if __name__ == "__main__":
    unittest.main()
