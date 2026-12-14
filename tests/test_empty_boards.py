import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from yojobs import weekly
from yojobs.history import History
from yojobs.sources import companies
from yojobs.store import Store

ASHBY_ONE = {"jobs": [{"title": "Platform Lead", "jobUrl": "https://jobs.ashbyhq.com/a/1", "location": "Berlin"}]}


class EmptyBoards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "db.sqlite")
        self.h = History(self.store.db)

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def run_boards(self, answers, boards=("ashby:full", "ashby:empty")):
        def fake(url, params=None):
            return answers[url.rsplit("/", 1)[1]]
        with mock.patch.object(companies, "get_json", fake), mock.patch.object(companies.time, "sleep"):
            return companies.fetch({"boards": list(boards), "_state": self.h}, None)

    def test_empty_board_is_remembered_from_its_first_empty_run(self):
        self.run_boards({"full": ASHBY_ONE, "empty": {"jobs": []}})
        first = self.h.get(companies.EMPTY_KEY)
        self.assertEqual(list(first), ["ashby:empty"])
        self.run_boards({"full": ASHBY_ONE, "empty": {"jobs": []}})
        self.assertEqual(self.h.get(companies.EMPTY_KEY), first)          # the date stays the first one

    def test_jobs_again_or_removed_from_config_clears_it(self):
        self.run_boards({"full": {"jobs": []}, "empty": {"jobs": []}})
        self.run_boards({"full": ASHBY_ONE, "empty": {"jobs": []}}, boards=("ashby:full",))
        self.assertEqual(self.h.get(companies.EMPTY_KEY), {})

    def test_a_failing_board_is_not_empty(self):
        def fake(url, params=None):
            raise OSError("404")
        with mock.patch.object(companies, "get_json", fake), mock.patch.object(companies.time, "sleep"):
            companies.fetch({"boards": ["ashby:gone"], "_state": self.h, "_problems": []}, None)
        self.assertEqual(self.h.get(companies.EMPTY_KEY), {})

    def test_weekly_lists_boards_empty_for_30_days(self):
        now = datetime.now(timezone.utc)
        self.h.set(companies.EMPTY_KEY, {"ashby:old": (now - timedelta(days=45)).isoformat(),
                                         "lever:new": (now - timedelta(days=3)).isoformat()})
        self.assertEqual([b["board"] for b in self.h.empty_boards()], ["ashby:old"])
        subject, text, html_body, _ = weekly.build(self.h, {})
        self.assertIn("1 empty board", subject)
        self.assertIn("Company boards with no jobs for 30+ days (1)", text)
        self.assertIn("ashby:old", text)
        self.assertNotIn("lever:new", text)
        self.assertIn("<b>ashby:old</b>: empty since", html_body)


if __name__ == "__main__":
    unittest.main()
