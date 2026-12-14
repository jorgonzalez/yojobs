import io
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

from yojobs import weekly
from yojobs.history import History
from yojobs.liveness import Checker
from yojobs.models import Job
from yojobs.store import Store


def http_error(code):
    return urllib.error.HTTPError("https://x", code, "x", {}, io.BytesIO(b""))


class FakeWeb:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def get(self, url, params=None):
        self.calls.append(url)
        answer = self.answers.get(url)
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            raise http_error(404)
        return answer


ASHBY_BOARD = {"jobs": [{"id": "01588154-db37-4a85-9cab-dcfe523045e1",
                         "jobUrl": "https://jobs.ashbyhq.com/upvest/01588154-db37-4a85-9cab-dcfe523045e1"}]}
PERSONIO_XML = b"<workzag-jobs><position><id>2915476</id></position></workzag-jobs>"


class IsOpen(unittest.TestCase):
    def checker(self, answers):
        web = FakeWeb(answers)
        return Checker(pause=0, json_get=web.get, bytes_get=web.get), web

    def test_greenhouse_us_and_eu(self):
        c, web = self.checker({"https://boards-api.greenhouse.io/v1/boards/acme/jobs/1": {"id": 1}})
        self.assertTrue(c.is_open("https://job-boards.greenhouse.io/acme/jobs/1"))
        self.assertFalse(c.is_open("https://job-boards.eu.greenhouse.io/jetbrains/jobs/4937064101"))  # 404
        self.assertEqual(web.calls[-1], "https://boards.eu.greenhouse.io/v1/boards/jetbrains/jobs/4937064101")

    def test_lever(self):
        uid = "4b765fc4-bfec-452e-97d4-c697a42af2a9"
        c, _ = self.checker({f"https://api.eu.lever.co/v0/postings/acme/{uid}": {"id": uid}})
        self.assertTrue(c.is_open(f"https://jobs.eu.lever.co/acme/{uid}"))
        self.assertFalse(c.is_open(f"https://jobs.lever.co/acme/{uid}"))

    def test_ashby_board_fetched_once(self):
        c, web = self.checker({"https://api.ashbyhq.com/posting-api/job-board/upvest": ASHBY_BOARD})
        self.assertTrue(c.is_open("https://jobs.ashbyhq.com/upvest/01588154-db37-4a85-9cab-dcfe523045e1"))
        self.assertFalse(c.is_open("https://jobs.ashbyhq.com/upvest/60c147b4-ee4b-4d0b-aeef-57f2b018bf84"))
        self.assertEqual(len(web.calls), 1)

    def test_personio(self):
        c, _ = self.checker({"https://syseleven.jobs.personio.de/xml": PERSONIO_XML})
        self.assertTrue(c.is_open("https://syseleven.jobs.personio.de/job/2915476?language=en"))
        self.assertFalse(c.is_open("https://syseleven.jobs.personio.de/job/1"))

    def test_unclear_answers_and_other_sites_are_none(self):
        c, web = self.checker({"https://boards-api.greenhouse.io/v1/boards/acme/jobs/2": http_error(503),
                               "https://api.ashbyhq.com/posting-api/job-board/down": http_error(500)})
        self.assertIsNone(c.is_open("https://job-boards.greenhouse.io/acme/jobs/2"))
        self.assertIsNone(c.is_open("https://jobs.ashbyhq.com/down/01588154-db37-4a85-9cab-dcfe523045e1"))
        calls = len(web.calls)
        self.assertIsNone(c.is_open("https://www.linkedin.com/jobs/view/123"))
        self.assertIsNone(c.is_open(""))
        self.assertEqual(len(web.calls), calls)   # no request for sites it can't check


class WeeklyDropsClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "db.sqlite")
        self.h = History(self.store.db)

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def test_closed_near_miss_is_not_listed_but_marked_done(self):
        def near(title, url):
            return Job(source="x", title=title, company=title, url=url, location="Berlin", description="VMs.",
                       published=datetime(2026, 12, 1, tzinfo=timezone.utc))
        self.h.add_near_misses([(near("Platform Lead A", "https://open"), "no Kubernetes in the ad"),
                                (near("Platform Lead B", "https://gone"), "no Kubernetes in the ad"),
                                (near("Platform Lead C", "https://unknown"), "no Kubernetes in the ad")])
        answers = {"https://open": True, "https://gone": False, "https://unknown": None}
        _, text, html_body, urls = weekly.build(self.h, {}, is_open=answers.get)
        self.assertIn("Platform Lead A", text)
        self.assertIn("Platform Lead C", text)
        self.assertNotIn("Platform Lead B", text)
        self.assertIn("(1 more already closed, not listed)", text)
        self.assertIn("1 more already closed, not listed.", html_body)
        self.assertIn("https://gone", urls)


if __name__ == "__main__":
    unittest.main()
