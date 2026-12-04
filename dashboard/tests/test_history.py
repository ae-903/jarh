"""Git metadata and collection growth: one history gives the same data on every machine."""

import os
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts dashboard/scripts on the import path)
from isnad_dashboard import history

ROOT = Path("unused")
SHA_1, SHA_2 = "1" * 40, "2" * 40


def log(*commits) -> str:
    """What `git log --name-status` prints for growth(): a header and the changed paths per commit."""
    return "".join(f"@@{sha}\x1f{date}\n\n" + "".join(f"{status}\t{path}\n" for status, path in changes)
                   for sha, date, changes in commits)


def git(log_text: str = "", shallow: str = "false", shown: str | None = None):
    """Stand-in for the git calls of the history module."""
    def run(_root, *args):
        if args[:2] == ("rev-parse", "--is-shallow-repository"):
            return f"{shallow}\n"
        if args[0] == "rev-parse":
            return f"{SHA_1}\n"
        if args[0] == "log":
            return log_text
        if args[0] == "show":
            return shown
        return None
    return run


def growth(log_text: str, shallow: str = "false") -> dict:
    with mock.patch.object(history, "_git", git(log_text, shallow)):
        return history.growth(ROOT)


def commit_info(shown: str) -> dict:
    with mock.patch.object(history, "_git", git(shown=shown)), mock.patch.dict(os.environ):
        os.environ.pop("GITHUB_SHA", None)
        return history.commit_info(ROOT)


ADD_TWO = [("A", "narrations/book-a/BKA-1.md"), ("A", "narrations/book-a/BKA-2.md")]


class TestDatesDoNotDependOnTheGitVersion(unittest.TestCase):
    """Older versions of git print the offset of a UTC date as +00:00, newer ones as Z."""

    def test_a_utc_date_is_written_the_same_whichever_git_printed_it(self):
        older = growth(log((SHA_1, "2026-11-24T20:12:49+00:00", ADD_TWO)))
        newer = growth(log((SHA_1, "2026-11-24T20:12:49Z", ADD_TWO)))
        self.assertEqual(older, newer)
        self.assertEqual(older["points"], [{"sha": "1111111", "date": "2026-11-24T20:12:49Z", "files": 2}])

    def test_a_date_in_another_zone_keeps_the_offset_of_the_commit(self):
        for date in ("2026-11-28T23:30:00-05:00", "2026-11-29T10:00:00+05:30", "2026-11-29T01:00:00+01:00"):
            with self.subTest(date=date):
                self.assertEqual(growth(log((SHA_1, date, ADD_TWO)))["points"][0]["date"], date)

    def test_the_commit_date_of_the_manifest_is_written_the_same_way(self):
        older = commit_info("2026-12-04T19:23:45+00:00\x1fA subject\n")
        newer = commit_info("2026-12-04T19:23:45Z\x1fA subject\n")
        self.assertEqual(older, newer)
        self.assertEqual(older, {"sha": SHA_1, "short": "1111111", "date": "2026-12-04T19:23:45Z",
                                 "subject": "A subject"})

    def test_a_subject_that_contains_an_offset_is_left_alone(self):
        info = commit_info("2026-12-04T19:23:45+00:00\x1fMeeting moved to 10:00+00:00\n")
        self.assertEqual((info["date"], info["subject"]), ("2026-12-04T19:23:45Z", "Meeting moved to 10:00+00:00"))


class TestGrowth(unittest.TestCase):
    def test_each_point_counts_the_narration_files_after_that_commit(self):
        result = growth(log(
            (SHA_1, "2026-11-28T14:44:02Z", ADD_TWO + [("A", "narrations/book-a/README.md"),
                                                        ("A", "narrators/N000001-hisham.md"),
                                                        ("A", "narrations/book-a/scan.pdf")]),
            (SHA_2, "2026-11-28T14:47:40Z", [("D", "narrations/book-a/BKA-1.md"),
                                             ("M", "narrations/book-a/BKA-2.md")])))
        self.assertEqual(result, {"available": True, "shallow": False, "points": [
            {"sha": "1111111", "date": "2026-11-28T14:44:02Z", "files": 2},
            {"sha": "2222222", "date": "2026-11-28T14:47:40Z", "files": 1}]})

    def test_a_shallow_clone_is_reported_with_the_points_it_has(self):
        result = growth(log((SHA_1, "2026-11-28T14:44:02Z", ADD_TWO)), shallow="true")
        self.assertTrue(result["shallow"])
        self.assertIn("shallow clone", result["reason"])
        self.assertEqual(len(result["points"]), 1)

    def test_no_git_history_leaves_the_chart_out(self):
        with mock.patch.object(history, "_git", lambda _root, *args: None):
            self.assertEqual(history.growth(ROOT),
                             {"available": False, "reason": "git history is not available", "points": []})


if __name__ == "__main__":
    unittest.main()
