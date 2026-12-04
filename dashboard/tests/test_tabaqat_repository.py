"""Read-only acceptance checks of the Ṭabaqāt data against the real repository.

Each named example first reads its premise from the source file with a small, separate scan (the
record still says what the example assumes).  When a record has since been edited the example is
skipped with a message instead of failing, so research edits never block the build; the invariants
below hold whatever the research says.  Nothing in the repository is modified: the reordering test
works on a temporary copy.
"""

import functools
import re
import shutil
import tempfile
import tomllib
import unicodedata
import unittest
from collections import Counter, defaultdict
from pathlib import Path

from helpers import REPO_ROOT, generate, validate
from isnad_dashboard.schemes import is_companion_wording, ordinal_in
from isnad_dashboard.text import strict_key

NARRATIONS = REPO_ROOT / "narrations"
CONFIG = REPO_ROOT / "dashboard" / "config"
ARABIC = re.compile(r"[؀-ۿ]")
ID_RE = re.compile(r"^N\d{6}$")
HISHAM, URWA, ZUHRI, MUAWIYA = "N000001", "N000002", "N000003", "N000005"


@functools.lru_cache(maxsize=1)
def dataset() -> dict:
    return generate(NARRATIONS, REPO_ROOT, CONFIG, generated_at="2000-01-01T00:00:00Z", include_history=False)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def record_path(nid: str) -> Path | None:
    return next(iter(sorted(NARRATIONS.rglob(f"{nid}.md"))), None)


def scanned_flows(nid: str) -> list[list[str]]:
    """The English flow lines of a record as lists of names: a simple scan, independent of the parser."""
    path = record_path(nid)
    if path is None:
        return []
    flows, in_flow = [], False
    for line in nfc(path.read_text(encoding="utf-8")).splitlines():
        if re.match(r"^#{1,6} ", line):
            in_flow = "flow" in line.lower()
            continue
        if not in_flow or "→" not in line:
            continue
        body = re.sub(r"^\s*\*\*(English|Arabic)[^*]*\*\*\s*", "", line).replace("**", "").strip()
        if body.lower().startswith("direction") or len(ARABIC.findall(body)) > len(re.findall(r"[A-Za-z]", body)):
            continue
        flows.append([part.strip() for part in body.split("→")])
    return flows


def bare(name: str) -> str:
    """A flow element without a trailing remark in parentheses (“ʿUrwa (his father)” → “ʿUrwa”)."""
    return re.sub(r"\s*\([^()]*\)\s*$", "", name).strip()


def listed_ids(folder: str) -> list[str]:
    """Narration IDs in the first column of the tables of a supplementary list (separate scan)."""
    out = []
    for path in sorted((REPO_ROOT / folder).glob("*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\|\s*\[([^\]]+)\]\(", line)
            if m:
                out.append(m.group(1).strip())
    return out


@unittest.skipUnless(NARRATIONS.is_dir(), "repository narrations/ directory not available")
class RepositoryCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = dataset()
        cls.tab = cls.data["tabaqat.json"]
        cls.review = cls.data["tabaqat_review.json"]
        cls.people = {n["id"]: n for n in cls.tab["narrators"]}
        cls.routes = {r["id"]: r for r in cls.tab["routes"]}
        cls.metrics = cls.tab["metrics"]
        cls.anchor = cls.tab["anchor"]["id"]
        cls.annotations = {a["id"]: a for a in cls.tab["annotations"]}

    def premise(self, condition, message: str):
        if not condition:
            self.skipTest(f"the repository no longer matches this example ({message}); the invariants still apply")

    def route_of(self, nid: str, suffix: str = "r1") -> dict:
        r = self.routes.get(f"{nid}#{suffix}")
        self.premise(r is not None, f"{nid} has no route {suffix}")
        return r

    def route_matching(self, nid: str, flow: list[str]) -> dict:
        """The route of a record whose recorded names are exactly those of a scanned flow line."""
        found = [r for r in self.tab["routes"] if r["nid"] == nid and [m["n"] for m in r["m"]] == [bare(x) for x in flow]]
        self.assertEqual(len(found), 1, f"{nid}: the flow {' → '.join(flow)} should be exactly one route")
        return found[0]

    def level_of(self, r: dict, ident: str) -> list:
        return [m["lv"] for m in r["m"] if m["id"] == ident]


class TestPublication(RepositoryCase):
    def test_the_data_validates_and_nothing_blocks_publication(self):
        self.assertEqual(validate(self.data), [])
        self.assertEqual(self.review["blocking"], [])
        self.assertEqual(self.data["quality.json"]["blocking"], [])

    def test_unfinished_research_is_listed_for_review_and_blocks_nothing(self):
        counted = Counter(i["queue"] for i in self.review["items"])
        for q in self.review["queues"]:
            self.assertEqual(q["count"], counted.get(q["id"], 0), q["id"])
        self.assertEqual(counted.get("blocking", 0), 0)
        self.assertEqual(counted.get("unresolved", 0), self.metrics["unresolved_mentions"])
        # Whatever is still open is reported: nobody is silently treated as finished.
        open_states = sum(v for k, v in self.metrics["states"].items() if k != "assigned")
        self.assertEqual(open_states, self.metrics["narrators"] - self.metrics["assigned"])
        if open_states:
            self.assertGreaterEqual(counted["classification"], 1)

    def test_every_repository_file_is_accounted_for(self):
        statuses = {f["status"] for f in self.review["files"]}
        self.assertLessEqual(statuses, {"read", "documentation", "empty", "unsupported", "not-read", "not-configured"})
        listed = {f["path"] for f in self.review["files"]}
        for folder in ("narrations", "narrators", "muallaq", "mursal_reports", "muntaqi_reports", "master-pdfs"):
            for path in (REPO_ROOT / folder).rglob("*"):
                if path.is_file() and not any(part.startswith(".") for part in path.relative_to(REPO_ROOT).parts):
                    self.assertIn(path.relative_to(REPO_ROOT).as_posix(), listed)


class TestPeople(RepositoryCase):
    def test_one_person_has_one_permanent_id(self):
        ids = [n["id"] for n in self.tab["narrators"]]
        self.assertEqual(len(ids), len(set(ids)))
        for ident in ids:
            self.assertRegex(ident, ID_RE)

    def test_people_are_counted_by_id_never_by_name_form(self):
        seen, forms = set(), set()
        for r in self.tab["routes"]:
            for m in r["m"]:
                if m["id"]:
                    seen.add(m["id"])
                    forms.add(m["n"])
        accepted = {i for i in seen if self.people[i]["identity"]["status"] == "accepted"}
        self.assertEqual(self.metrics["narrators"], len(accepted))
        self.assertGreater(len(forms), len(accepted), "the records use more name forms than there are people")
        self.assertEqual(sum(1 for n in self.tab["narrators"] if n["occurs"]), len(accepted))

    def test_the_recorded_form_of_every_mention_is_kept_as_written(self):
        texts = {}
        for r in self.tab["routes"]:
            text = texts.setdefault(r["path"], nfc((REPO_ROOT / r["path"]).read_text(encoding="utf-8")))
            for m in r["m"]:
                if m["k"] == "narrator":
                    self.assertIn(m["n"], text, f"{r['id']}: “{m['n']}” is not what the record says")

    def test_a_form_shared_by_several_people_is_never_resolved_by_a_global_alias(self):
        by_form = defaultdict(lambda: defaultdict(set))
        for r in self.tab["routes"]:
            for m in r["m"]:
                if m["id"]:
                    by_form[m["n"]][m["id"]].add(m["res"])
        for form, ids in by_form.items():
            if len(ids) > 1:
                for ident, bases in ids.items():
                    self.assertNotIn("global-alias", bases, f"“{form}” names several people; {ident} needs a scoped rule")

    def test_within_one_record_a_form_names_one_person_unless_a_position_is_mapped(self):
        seen = {}
        for r in self.tab["routes"]:
            for m in r["m"]:
                if m["id"] and m["res"] != "mapping":
                    self.assertEqual(seen.setdefault((r["nid"], m["n"]), m["id"]), m["id"], f"{r['nid']}: “{m['n']}”")

    def test_unresolved_mentions_are_kept_apart_from_people(self):
        self.assertEqual(len(self.tab["unresolved"]), self.metrics["unresolved_mentions"])
        register = tomllib.loads((CONFIG / "narrator_identities.toml").read_text(encoding="utf-8"))
        accepted_everywhere = set()
        for ident in register["identity"]:
            if ident.get("status", "accepted") in {"accepted", "confirmed"}:
                forms = list(ident.get("aliases", [])) + ([ident["name"]] if ident.get("name_is_alias", True) else [])
                accepted_everywhere |= {strict_key(f) for f in forms}
        for u in self.tab["unresolved"]:
            m = self.routes[u["route"]]["m"][u["pos"]]
            self.assertEqual((m["id"], m["res"], m["n"]), (None, "unresolved", u["form"]))
            self.assertFalse(strict_key(u["form"]) in accepted_everywhere,
                             f"“{u['form']}” is accepted for one person everywhere and should have been resolved")
            for c in u["candidates"]:
                self.assertIn(c["id"], self.people, "candidates are suggestions among registered people")

    def test_people_declared_distinct_stay_distinct(self):
        register = tomllib.loads((CONFIG / "narrator_identities.toml").read_text(encoding="utf-8"))
        rules = [rule for rule in register.get("distinct", []) if rule.get("ids")]
        self.assertTrue(rules)
        for rule in rules:
            self.assertEqual(len(set(rule["ids"])), len(rule["ids"]))
            for ident in rule["ids"]:
                self.assertIn(ident, self.people)
            self.assertTrue(str(rule.get("evidence", "")).strip(), "a distinct rule states its evidence")

    def test_candidate_duplicates_are_listed_and_not_merged(self):
        for group in self.review["candidate_duplicates"]:
            ids = group["ids"]
            self.assertGreaterEqual(len(set(ids)), 2)
            for ident in ids:
                self.assertIn(ident, self.people)


class TestHishamIbnUrwa(RepositoryCase):
    def test_his_name_forms_are_one_person(self):
        self.premise(HISHAM in self.people, "N000001 is not registered")
        h = self.people[HISHAM]
        forms = {f["form"]: f["n"] for f in h["forms"]}
        self.premise(len(forms) >= 2, "only one name form is recorded for him")
        self.assertEqual(sum(forms.values()), h["n_mentions"])
        self.assertEqual(sum(1 for n in self.tab["narrators"] if n["name"] == h["name"]), 1)
        self.assertEqual(h["identity"]["status"], "accepted")

    def test_the_bare_name_is_not_an_alias_of_his(self):
        self.premise(HISHAM in self.people, "N000001 is not registered")
        h = self.people[HISHAM]
        self.assertNotIn("Hishām", [h["name"], *h["aliases"]])
        others = [n for n in self.tab["narrators"] if n["id"] != HISHAM and n["name"].startswith("Hishām ")]
        self.premise(others, "no other Hishām is registered")
        for other in others:
            self.assertNotEqual(other["id"], HISHAM)
            self.assertFalse(set(f["form"] for f in other["forms"]) & set(f["form"] for f in h["forms"]))


class TestAbuMuawiya(RepositoryCase):
    """One man (N000005), ninth generation, level 3 through Hishām and level 4 through al-Aʿmash."""

    def scanned(self, nid: str) -> list[tuple[list[str], int]]:
        """(flow, steps between him and ʿĀʾisha) for every flow line of the record that names him."""
        out = []
        for flow in scanned_flows(nid):
            at = [i for i, name in enumerate(flow) if name.startswith("Abū Muʿāwiya")]
            if len(at) == 1 and flow[-1].startswith("ʿĀʾish") and not any("[" in x or "(" in x for x in flow):
                out.append((flow, len(flow) - 1 - at[0]))
        return out

    def test_he_is_one_person_under_one_id(self):
        self.premise(MUAWIYA in self.people, "N000005 is not registered")
        self.assertEqual(sum(1 for n in self.tab["narrators"] if n["id"] == MUAWIYA), 1)
        m = self.people[MUAWIYA]
        self.assertGreaterEqual(len(m["forms"]), 2, "several recorded forms, one person")
        self.assertEqual(sum(f["n"] for f in m["forms"]), m["n_mentions"])

    def test_his_generation_is_the_ninth_as_quoted(self):
        self.premise(MUAWIYA in self.people, "N000005 is not registered")
        m = self.people[MUAWIYA]
        self.premise(m["state"] == "assigned", "his classification is no longer an accepted assertion")
        self.assertEqual(m["tabaqa"], 9)
        accepted = [a for a in m["assertions"] if a["status"] == "accepted"]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(ordinal_in(accepted[0]["phrase"]), 9)
        self.assertIn(accepted[0]["phrase"], accepted[0]["quote"])

    def test_level_three_through_hisham_and_level_four_through_al_amash(self):
        via_hisham, via_amash = self.scanned("MUS-1422b"), self.scanned("MUS-1422d")
        self.premise(via_hisham and {steps for _, steps in via_hisham} == {3} and "Hishām" in via_hisham[0][0][3],
                     "MUS-1422b no longer records him three steps from ʿĀʾisha, from Hishām")
        self.premise(via_amash and {steps for _, steps in via_amash} == {4} and "Aʿmash" in via_amash[0][0][3],
                     "MUS-1422d no longer records him four steps from ʿĀʾisha, from al-Aʿmash")
        for flow, _ in via_hisham:
            b = self.route_matching("MUS-1422b", flow)
            self.assertEqual(self.level_of(b, MUAWIYA), [3])
            self.assertEqual([m["lv"] for m in b["m"]], [5, 4, 3, 2, 1, 0])
            self.assertEqual(b["m"][3]["id"], HISHAM)
        for flow, _ in via_amash:
            d = self.route_matching("MUS-1422d", flow)
            self.assertEqual(self.level_of(d, MUAWIYA), [4])
            self.assertEqual([m["lv"] for m in d["m"]], [6, 5, 4, 3, 2, 1, 0])
            self.assertEqual([m["id"] for m in d["m"]][2], MUAWIYA)
        levels = self.people[MUAWIYA]["levels"]
        self.assertIn(3, levels)
        self.assertIn(4, levels)
        self.assertEqual(self.people[MUAWIYA]["tabaqa"], 9, "one generation, two levels")


class TestGenerationsAndLevelsOfThePlan(RepositoryCase):
    def test_urwa_third_generation_level_one_hisham_fifth_generation_level_two(self):
        flows = scanned_flows("MUS-1422b")
        self.premise(flows and flows[0][-3:] == ["Hishām ibn ʿUrwa", "ʿUrwa ibn al-Zubayr", "ʿĀʾisha bint Abī Bakr"],
                     "MUS-1422b no longer ends Hishām → ʿUrwa → ʿĀʾisha")
        r = self.route_matching("MUS-1422b", flows[0])
        self.assertEqual((self.level_of(r, URWA), self.level_of(r, HISHAM)), ([1], [2]))
        self.premise(self.people[URWA]["state"] == "assigned" and self.people[HISHAM]["state"] == "assigned",
                     "their classifications are no longer accepted assertions")
        self.assertEqual((self.people[URWA]["tabaqa"], self.people[HISHAM]["tabaqa"]), (3, 5))

    def test_al_zuhri_fourth_generation_level_two(self):
        flows = scanned_flows("MUS-1422c")
        self.premise(len(flows) == 1 and flows[0][-1].startswith("ʿĀʾish") and "Zuhrī" in flows[0][-3],
                     "MUS-1422c no longer ends al-Zuhrī → ʿUrwa → ʿĀʾisha")
        self.assertEqual(self.level_of(self.route_of("MUS-1422c"), ZUHRI), [2])
        self.premise(self.people[ZUHRI]["state"] == "assigned", "his classification is no longer an accepted assertion")
        self.assertEqual(self.people[ZUHRI]["tabaqa"], 4)

    def test_a_generation_is_never_derived_from_a_level(self):
        # People of different generations stand at the same level, and one generation spans several levels.
        by_level = defaultdict(set)
        for n in self.tab["narrators"]:
            if n["tabaqa"] is not None:
                for level in n["levels"]:
                    by_level[level].add(n["tabaqa"])
        self.premise(by_level, "no classified narrator has an exact level")
        self.assertTrue(any(len(generations) > 1 for generations in by_level.values()))


class TestRoutesAndLevels(RepositoryCase):
    def test_every_route_keeps_the_positions_of_the_recorded_chain(self):
        occurrences = {o["id"]: o for o in self.data["occurrences.json"]["occurrences"]}
        self.assertEqual(set(occurrences), set(self.routes))
        for rid, r in self.routes.items():
            self.assertEqual([m["n"] for m in r["m"]], [m["n"] for m in occurrences[rid]["m"]], rid)

    def test_the_anchor_is_never_supplied(self):
        # BUK-3896 ends at ʿUrwa in his own words.
        flows = scanned_flows("BUK-3896")
        self.premise(len(flows) == 1 and not any(name.startswith("ʿĀʾish") for name in flows[0]),
                     "BUK-3896 now records ʿĀʾisha in its chain")
        r = self.route_of("BUK-3896")
        self.assertEqual([m["n"] for m in r["m"]], flows[0], "no position is added to the recorded chain")
        self.assertNotIn(self.anchor, [m["id"] for m in r["m"]])
        self.assertEqual((r["anchored"], r["anchor_pos"], r["status"]), (False, None, "unanchored"))
        self.assertTrue(all(m["lv"] is None and m["min"] is None for m in r["m"]))
        self.assertIn("not supplied", r["note"])

    def test_no_route_has_levels_unless_it_records_the_anchor(self):
        for rid, r in self.routes.items():
            has_anchor = any(m["id"] == self.anchor for m in r["m"])
            self.assertEqual(r["anchored"], has_anchor, rid)
            if not has_anchor:
                self.assertEqual(r["status"], "unanchored", rid)
                self.assertTrue(all(m["lv"] is None for m in r["m"]), rid)

    def test_exact_levels_count_recorded_steps_and_stop_at_the_first_problem(self):
        for rid, r in self.routes.items():
            if not r["anchored"]:
                continue
            a = r["anchor_pos"]
            steps, exact = 0, True
            for i in range(a - 1, -1, -1):
                m = r["m"][i]
                if m["ls"] == "placeholder":
                    exact = False
                    continue
                steps += 1
                if m["ls"] == "exact":
                    self.assertTrue(exact, f"{rid}: an exact level beyond an omission, a citation or a marked break")
                    self.assertEqual(m["lv"], steps, rid)
                else:
                    exact = False
                    self.assertIsNone(m["lv"], rid)
                    if m["min"] is not None:
                        self.assertEqual(m["min"], steps, rid)
            self.assertEqual(r["status"], "exact" if all(m["ls"] in {"exact", "anchor"} for m in r["m"][:a + 1]) else "partial", rid)

    def test_teacher_student_links_are_exactly_the_recorded_adjacent_transmissions(self):
        types = self.tab["annotation_types"]
        recorded = defaultdict(set)
        for r in self.tab["routes"]:
            if not r["independent"]:
                continue
            broken = {(a["from"], a["to"]) for a in r["ann"] if a["scope"] == "edge" and types[a["t"]]["effect"] == "break"}
            for i, link in enumerate(r["links"]):
                a, b = r["m"][i], r["m"][i + 1]
                if a["id"] and b["id"] and link == ">" and (i, i + 1) not in broken:
                    recorded[(a["id"], b["id"])].add(r["nid"])
        teachers = {(n["id"], rel["id"]): set(rel["records"]) for n in self.tab["narrators"] for rel in n["teachers"]}
        students = {(rel["id"], n["id"]): set(rel["records"]) for n in self.tab["narrators"] for rel in n["students"]}
        self.assertEqual(teachers, dict(recorded))
        self.assertEqual(students, dict(recorded))

    def test_a_missing_link_is_preserved_and_no_direct_transmission_is_asserted(self):
        # TKK-1445 records Hishām → ʿĀʾisha; the munqaṭiʿ list marks the missing link.
        flows = scanned_flows("TKK-1445")
        self.premise(len(flows) == 1 and flows[0][-2].startswith("Hishām") and flows[0][-1].startswith("ʿĀʾish"),
                     "TKK-1445 no longer records Hishām directly before ʿĀʾisha")
        self.premise("TKK-1445" in listed_ids("muntaqi_reports"), "TKK-1445 is no longer in the munqaṭiʿ list")
        r = self.route_of("TKK-1445")
        last = len(r["m"]) - 1
        self.assertEqual([m["n"] for m in r["m"]], flows[0], "the chain is shown as recorded")
        self.assertNotIn(URWA, [m["id"] for m in r["m"]], "the missing narrator is not inserted")
        self.assertEqual((r["m"][last - 1]["id"], r["m"][last]["id"]), (HISHAM, self.anchor))
        self.assertIn({"a": "munqati:TKK-1445", "t": "munqati", "scope": "edge", "from": last - 1, "to": last}, r["ann"])
        self.assertEqual(r["status"], "partial")
        h = r["m"][last - 1]
        self.assertEqual((h["ls"], h["lv"], h["min"]), ("beyond-break", None, 1))
        hisham, aisha = self.people[HISHAM], self.people[self.anchor]
        self.assertFalse(any(t["id"] == self.anchor and "TKK-1445" in t["records"] for t in hisham["teachers"]))
        self.assertFalse(any(s["id"] == HISHAM and "TKK-1445" in s["records"] for s in aisha["students"]))
        self.assertTrue(any(b["id"] == self.anchor and "TKK-1445" in b["records"] and "munqati:TKK-1445" in b["ann"]
                            for b in hisham["broken_links"]))

    def test_a_name_recorded_twice_in_one_chain_keeps_both_occurrences(self):
        flows = scanned_flows("MSC-7376")
        self.premise(len(flows) == 1, "MSC-7376 no longer has a single flow")
        names = [bare(x) for x in flows[0]]
        twice = [name for name, n in Counter(names).items() if n == 2]
        self.premise(twice == ["ʿUrwa"], "MSC-7376 no longer records ʿUrwa twice")
        r = self.route_of("MSC-7376")
        positions = [i for i, name in enumerate(names) if name == "ʿUrwa"]
        self.assertEqual([m["n"] for m in r["m"]], names, "neither occurrence is dropped or renamed")
        for i, written in enumerate(flows[0]):
            if written != names[i]:
                self.assertIn(written[len(names[i]):].strip(" ()"), " ".join(r["m"][i]["no"]), "the record's remark is kept")
        self.assertEqual([r["m"][i]["id"] for i in positions], [URWA, URWA])
        self.assertEqual(r["repeated"], {URWA: positions})
        self.assertEqual(sum(1 for n in self.tab["narrators"] if n["id"] == URWA), 1, "still one person")
        mentions = sum(1 for x in self.tab["routes"] for m in x["m"] if m["id"] == URWA)
        self.assertEqual(self.people[URWA]["n_mentions"], mentions)

    def test_a_reproduced_route_is_kept_labelled_and_is_not_independent_evidence(self):
        path = record_path("MKM-3129")
        self.premise(path is not None and "The following chain is from" in path.read_text(encoding="utf-8"),
                     "MKM-3129 no longer says that its chain is taken from another record")
        r = self.route_of("MKM-3129")
        self.assertIn("MKM-3129", [rec["id"] for rec in self.tab["records"]], "the record is preserved")
        self.assertEqual((r["borrowed"], r["independent"]), (True, False))
        self.assertEqual(r["borrowed_from"], ["MUS-1422c"])
        self.assertTrue(r["excluded"])
        for m in r["m"]:
            if m["id"]:
                person = self.people[m["id"]]
                self.assertNotIn("MKM-3129", person["records"])
                self.assertIn("MKM-3129", person["borrowed_records"])

    def test_route_counts_separate_independent_from_reproduced_routes(self):
        borrowed = sum(1 for r in self.tab["routes"] if r["borrowed"])
        independent = sum(1 for r in self.tab["routes"] if r["independent"])
        m = self.metrics
        self.assertEqual((m["routes_borrowed"], m["routes_independent"]), (borrowed, independent))
        self.assertEqual(m["routes"], len(self.tab["routes"]))
        self.assertEqual(self.data["summary.json"]["confirmed"]["occurrences"], independent)
        keys = [r["key"] for r in self.tab["routes"]]
        self.assertEqual(len(keys), len(set(keys)), "every route has its own stable key")


class TestSupplementaryAnnotations(RepositoryCase):
    LISTS = ("muallaq", "mursal_reports", "muntaqi_reports")

    def test_annotations_never_add_documentary_records(self):
        files = [p for p in NARRATIONS.rglob("*") if p.is_file() and not p.name.lower().startswith("readme")
                 and not p.name.startswith(".") and p.suffix.lower() in {".md", ".markdown", ""}]
        rows = sum(len(listed_ids(folder)) for folder in self.LISTS)
        self.premise(rows > 0, "the supplementary lists are empty")
        self.assertEqual(len(self.tab["annotations"]), rows, "every row of every list is read")
        self.assertEqual(sum(self.metrics["annotations"].values()), rows)
        self.assertEqual(self.metrics["records"], len(files), "documentary records are the narration files only")
        self.assertEqual(self.data["summary.json"]["confirmed"]["narrations"], len(files))
        self.assertEqual(len(self.tab["records"]), len(files))
        annotated = {a["narration_id"] for a in self.tab["annotations"] if a["status"] != "unknown-narration"}
        self.assertEqual(self.metrics["annotated_records"], len(annotated))
        self.assertLessEqual(annotated, {rec["id"] for rec in self.tab["records"]})

    def test_every_annotation_is_attached_to_its_own_record_or_listed_for_review(self):
        open_items = " ".join(i["title"] for i in self.review["items"] if i["queue"] == "annotations")
        for a in self.tab["annotations"]:
            for t in a["targets"]:
                r = self.routes[t["occurrence"]]
                self.assertEqual(r["nid"], a["narration_id"], a["id"])
                self.assertEqual(r["key"], t["route"], a["id"])
                self.assertIn(a["id"], [x["a"] for x in r["ann"]])
            if a["status"] in {"unknown-narration", "unlocated"}:
                self.assertEqual(a["targets"], [])
                self.assertIn(a["id"], open_items)

    def test_duq_1748_each_annotation_sits_on_its_own_route(self):
        flows = scanned_flows("DUQ-1748")
        self.premise(len(flows) == 2 and {flows[0][-1], flows[1][-1]} == {"Ibn Masʿūd", "Abū ʿUbayda"},
                     "DUQ-1748 no longer has one route ending at Ibn Masʿūd and one ending at Abū ʿUbayda")
        self.premise("munqati:DUQ-1748" in self.annotations and "mursal:DUQ-1748" in self.annotations,
                     "DUQ-1748 is no longer in both lists")
        broken, = self.annotations["munqati:DUQ-1748"]["targets"]
        r = self.routes[broken["occurrence"]]
        self.assertEqual(r["m"][-1]["n"], "Ibn Masʿūd")
        self.assertEqual((r["m"][broken["from"]]["n"], r["m"][broken["to"]]["n"]), ("Abū ʿUbayda", "Ibn Masʿūd"))
        self.assertEqual(broken["scope"], "edge")
        ends, = self.annotations["mursal:DUQ-1748"]["targets"]
        other = self.routes[ends["occurrence"]]
        self.assertNotEqual(other["id"], r["id"])
        self.assertEqual((ends["scope"], other["m"][ends["to"]]["n"], ends["to"]), ("terminal", "Abū ʿUbayda", len(other["m"]) - 1))
        self.assertEqual([a["a"] for a in r["ann"]], ["munqati:DUQ-1748"])
        self.assertEqual([a["a"] for a in other["ann"]], ["mursal:DUQ-1748"])

    def test_mkb_69_the_break_is_on_one_branch_only(self):
        self.premise("munqati:MKB-69" in self.annotations, "MKB-69 is no longer in the munqaṭiʿ list")
        branches = [r for r in self.tab["routes"] if r["nid"] == "MKB-69"]
        self.premise(len(branches) == 2, "MKB-69 no longer has two branches")
        target, = self.annotations["munqati:MKB-69"]["targets"]
        marked = self.routes[target["occurrence"]]
        clean, = [r for r in branches if r["id"] != marked["id"]]
        names = [m["n"] for m in marked["m"]]
        self.assertEqual((names[target["from"]], names[target["to"]]), ("ʿUmar ibn Muḥammad", "Sufyān al-Thawrī"))
        self.assertEqual(target["to"], target["from"] + 1)
        self.assertEqual((clean["ann"], clean["status"]), ([], "exact"), "the other branch is untouched")
        self.assertEqual(marked["status"], "partial")
        self.assertEqual([m["lv"] for m in marked["m"][target["to"]:]], [3, 2, 1, 0], "exact up to the marked break")
        self.assertEqual({m["ls"] for m in marked["m"][:target["to"]]}, {"beyond-break"})

    def test_annotations_stay_on_their_route_when_the_routes_are_reordered(self):
        self.premise(all(k in self.annotations for k in ("munqati:DUQ-1748", "mursal:DUQ-1748", "munqati:MKB-69")),
                     "the annotated examples are no longer in the lists")
        duq, mkb = record_path("DUQ-1748"), record_path("MKB-69")
        text = duq.read_text(encoding="utf-8")
        parts = re.split(r"(?m)^(?=## )", text)
        one = next((i for i, p in enumerate(parts) if p.startswith("## Route 1")), None)
        two = next((i for i, p in enumerate(parts) if p.startswith("## Route 2")), None)
        branch = re.compile(r"(\[[^\[\]]+\]) / (\[[^\[\]]+\])")
        mkb_text = mkb.read_text(encoding="utf-8")
        self.premise(one is not None and two is not None and branch.search(mkb_text),
                     "the two records are no longer laid out as two numbered routes and two bracketed branches")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(CONFIG, root / "dashboard" / "config")
            for folder in self.LISTS:
                shutil.copytree(REPO_ROOT / folder, root / folder)
            for path in (duq, mkb):
                target = root / path.relative_to(REPO_ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, target)

            def build() -> dict:
                # Only these two records are copied, so register entries about other records dangle here;
                # the datasets are read without the publication check.
                data = generate(root / "narrations", root, root / "dashboard" / "config", commit={"sha": None},
                                slug="example/repo", generated_at="2000-01-01T00:00:00Z", include_history=False)
                tab = data["tabaqat.json"]
                routes = {r["id"]: r for r in tab["routes"]}
                out = {}
                for a in tab["annotations"]:
                    if a["narration_id"] in {"DUQ-1748", "MKB-69"}:
                        t, = a["targets"]
                        names = [m["n"] for m in routes[t["occurrence"]]["m"]]
                        out[a["id"]] = {"key": t["route"], "scope": t["scope"], "occurrence": t["occurrence"],
                                        "from": names[t["from"]] if t["from"] is not None else None,
                                        "to": names[t["to"]] if t["to"] is not None else None, "names": names,
                                        "levels": [(m["ls"], m["lv"], m["min"]) for m in routes[t["occurrence"]]["m"]],
                                        "issues": a["issues"]}
                return out

            def write(duq_text: str, mkb_new: str) -> dict:
                (root / duq.relative_to(REPO_ROOT)).write_text(duq_text, encoding="utf-8")
                (root / mkb.relative_to(REPO_ROOT)).write_text(mkb_new, encoding="utf-8")
                return build()

            before = build()
            # 1. The numbered route sections change places in the file; the branches change places in the flow.
            moved = list(parts)
            moved[one], moved[two] = moved[two], moved[one]
            after_move = write("".join(moved), branch.sub(r"\2 / \1", mkb_text))
            # 2. The routes are also renumbered: what was "Route 1" is now headed "Route 2" and vice versa.
            renumbered = list(parts)
            renumbered[one] = parts[one].replace("## Route 1", "## Route 2", 1)
            renumbered[two] = parts[two].replace("## Route 2", "## Route 1", 1)
            renumbered[one], renumbered[two] = renumbered[two], renumbered[one]
            after_renumbering = write("".join(renumbered), branch.sub(r"\2 / \1", mkb_text))
        stable = ("key", "scope", "from", "to", "names", "levels")
        self.assertEqual(set(before), {"munqati:DUQ-1748", "mursal:DUQ-1748", "munqati:MKB-69"})
        for after in (after_move, after_renumbering):
            self.assertEqual(set(after), set(before))
            for key in before:
                for field in stable:
                    self.assertEqual(before[key][field], after[key][field], f"{key}: {field}")
        # Moving a numbered section does not renumber it, so nothing at all changes for DUQ-1748 …
        for key in ("munqati:DUQ-1748", "mursal:DUQ-1748"):
            self.assertEqual(after_move[key], before[key])
        # … the branches of MKB-69 have no numbers of their own: the branch letter follows the order,
        self.assertNotEqual(before["munqati:MKB-69"]["occurrence"], after_move["munqati:MKB-69"]["occurrence"])
        # and renumbering DUQ-1748 moves the route number while the annotation stays on the same chain.
        for key in ("munqati:DUQ-1748", "mursal:DUQ-1748"):
            self.assertNotEqual(before[key]["occurrence"], after_renumbering[key]["occurrence"])
            self.assertEqual(before[key]["issues"], [])
            self.assertTrue(after_renumbering[key]["issues"], "the list's own route number no longer fits and is flagged")
        # The repository's own files were only read.
        self.assertEqual(text, duq.read_text(encoding="utf-8"))
        self.assertEqual(mkb_text, mkb.read_text(encoding="utf-8"))


class TestClassificationEvidence(RepositoryCase):
    def test_the_scheme_is_twelve_generations_each_with_its_quoted_definition(self):
        scheme = self.tab["scheme"]
        self.assertEqual([t["n"] for t in scheme["tabaqat"]], list(range(1, 13)))
        for t in scheme["tabaqat"]:
            self.assertTrue(ARABIC.search(t["arabic"]), f"generation {t['n']} has no quoted definition")
        self.assertTrue(scheme["title"] and scheme["edition"] and scheme["definitions_citation"])
        self.assertIn("ranks", scheme["ranks_note"].lower(), "the twelve ranks of evaluation are kept apart from the generations")

    def test_every_accepted_generation_is_a_quoted_statement_of_the_source(self):
        scheme = self.tab["scheme"]
        accepted = 0
        for n in self.tab["narrators"]:
            mine = [a for a in n["assertions"] if a["status"] == "accepted"]
            if n["tabaqa"] is None:
                self.assertEqual(mine, [], f"{n['id']}: an accepted assertion that assigns nothing")
                continue
            accepted += 1
            self.assertEqual(len(mine), 1, f"{n['id']}: exactly one accepted generation")
            a = mine[0]
            self.assertEqual(a["tabaqa"], n["tabaqa"])
            self.assertTrue(a["quote"].strip() and a["entry"].strip() and a["page"].strip() and a["url"].strip(), n["id"])
            self.assertIn(a["phrase"], a["quote"], f"{n['id']}: the wording is not in the quoted entry")
            if a["basis"] == "definition":
                self.assertEqual(a["tabaqa"], scheme["companions"], n["id"])
                self.assertTrue(is_companion_wording(a["quote"]), n["id"])
            else:
                self.assertEqual(ordinal_in(a["phrase"]), a["tabaqa"], f"{n['id']}: the wording names another generation")
            self.assertEqual(n["identity"]["status"], "accepted", f"{n['id']}: classified before being identified")
        self.assertEqual(accepted, sum(1 for n in self.tab["narrators"] if n["state"] == "assigned"))

    def test_nobody_is_classified_from_an_unsettled_record(self):
        for n in self.tab["narrators"]:
            if n["state"] != "assigned":
                self.assertIsNone(n["tabaqa"], f"{n['id']} ({n['state']})")
            if n["state"] == "disputed":
                self.assertGreaterEqual(len({a["tabaqa"] for a in n["assertions"]}), 2, n["id"])
            if n["state"] in {"no-entry", "no-statement", "ambiguous"}:
                self.assertTrue(n["lookups"], f"{n['id']}: the search that found nothing is recorded")
                self.assertTrue(n["lookups"][0]["queries"] or n["lookups"][0]["quote"] or n["lookups"][0]["candidates"], n["id"])

    def test_the_classification_counts_add_up(self):
        m = self.metrics
        occurring = [n for n in self.tab["narrators"] if n["occurs"] and n["identity"]["status"] == "accepted"]
        self.assertEqual(Counter(n["state"] for n in occurring), Counter({k: v for k, v in m["states"].items() if v}))
        self.assertEqual(m["assigned"] + m["awaiting_classification"] + m["no_generation_in_source"], m["narrators"])
        per_generation = Counter(n["tabaqa"] for n in occurring if n["tabaqa"] is not None)
        self.assertEqual({t["n"]: t["narrators"] for t in self.tab["scheme"]["tabaqat"] if t["narrators"]}, dict(per_generation))


class TestProfiles(RepositoryCase):
    def test_profiles_are_joined_by_id_and_empty_ones_await_research(self):
        files = [p for p in (REPO_ROOT / "narrators").iterdir() if p.is_file() and re.match(r"N\d{6}", p.name)]
        self.premise(files, "there are no narrator profiles")
        profiles = self.data["tabaqat_profiles.json"]["profiles"]
        self.assertEqual(sorted(profiles), sorted({p.name[:7] for p in files}))
        self.assertEqual(self.metrics["profiles"]["total"], len(profiles))
        for ident, profile in profiles.items():
            self.assertTrue(profile["path"].startswith(f"narrators/{ident}"))
            if ident in self.people:
                n = self.people[ident]
                self.assertEqual(n["profile"]["path"], profile["path"])
                empty = not (REPO_ROOT / profile["path"]).read_text(encoding="utf-8").strip()
                self.assertEqual(n["research"] == "profile-empty", empty or not profile["entries"], ident)
        self.assertEqual(self.metrics["profiles"]["empty"] + self.metrics["profiles"]["researched"], len(profiles))


if __name__ == "__main__":
    unittest.main()
