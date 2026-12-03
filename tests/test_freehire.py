import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from yojobs import weekly
from yojobs.sources import freehire

FIXTURE = json.loads((Path(__file__).parent / "fixture_freehire.json").read_text())


def page(jobs, total=None):
    return {"data": jobs, "meta": {"total": len(jobs) if total is None else total}}


class ToJob(unittest.TestCase):
    def setUp(self):
        self.hybrid, self.remote, self.unknown = FIXTURE["data"]

    def test_fields(self):
        j = freehire.to_job(self.hybrid, found_by="SRE, Platform · Germany")
        self.assertEqual(j.source, "freehire")
        self.assertEqual(j.company, "Openchip")
        self.assertEqual(j.url, "https://freehire.me/jobs/" + self.hybrid["public_slug"])
        self.assertEqual(j.location, "Karlsruhe, Baden-Württemberg, Germany")
        self.assertIs(j.remote, False)
        self.assertEqual(j.work_mode, "hybrid")
        self.assertEqual(j.found_by, "SRE, Platform · Germany")
        self.assertTrue(j.description)

    def test_date_is_first_seen_by_freehire(self):
        j = freehire.to_job(self.remote)          # posted_at 1 Dec 00:00, created_at 1 Dec 23:01
        self.assertEqual(j.published, datetime(2026, 12, 1, 23, 1, 38, tzinfo=timezone.utc))

    def test_remote_location_says_remote(self):
        j = freehire.to_job(self.remote)
        self.assertIs(j.remote, True)
        self.assertEqual(j.location, "Remote, Poland")

    def test_unknown_work_mode(self):
        self.assertIsNone(freehire.to_job(self.unknown).remote)

    def test_location_from_cities_or_worldwide(self):
        self.assertEqual(freehire._location({"cities": ["Berlin"], "countries": ["de"]}), "Berlin, DE")
        j = freehire.to_job({"public_slug": "x", "title": "Head of SRE", "company": "Acme",
                             "work_mode": "remote", "regions": ["global"]})
        self.assertEqual(j.location, "Remote, Worldwide")


class Helpers(unittest.TestCase):
    def test_label(self):
        self.assertEqual(freehire.label('title:SRE OR title:"Site Reliability"'), "SRE, Site Reliability")

    def test_days_back(self):
        now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
        self.assertEqual(freehire.days_back(now - timedelta(hours=5), now), 1)
        self.assertEqual(freehire.days_back(now - timedelta(hours=30), now), 2)
        self.assertEqual(freehire.days_back(None, now), 3)

    def test_weekly_labels(self):
        labels = weekly.search_labels({"freehire": {"enabled": True, "searches": ["title:SRE OR title:DevOps"]}})
        self.assertEqual(labels["freehire"], ["SRE, DevOps · Germany", "SRE, DevOps · remote EU/worldwide"])
        self.assertNotIn("freehire", weekly.search_labels({"freehire": {"enabled": False}}))


class Fetch(unittest.TestCase):
    def run_fetch(self, answers, cfg=None):
        calls = []

        def fake(url, params):
            calls.append(params)
            return answers.pop(0) if answers else page([])
        with mock.patch.object(freehire, "get_json", fake), mock.patch.object(freehire.time, "sleep"):
            jobs = freehire.fetch(cfg or {}, datetime.now(timezone.utc) - timedelta(hours=6))
        return jobs, calls

    def test_one_request_per_search_and_place(self):
        jobs, calls = self.run_fetch([page(FIXTURE["data"])])
        self.assertEqual(len(calls), 4)                  # 2 searches × 2 places, one page each
        first = calls[0]
        self.assertEqual(first["countries"], "de")
        self.assertEqual(first["open_within_days"], 1)
        self.assertEqual(first["source_type_exclude"], "aggregator,social")
        self.assertEqual(first["description_format"], "text")
        self.assertEqual(calls[1]["work_mode"], "remote")
        self.assertEqual(calls[1]["regions"], "eu,global")
        self.assertEqual(len(jobs), 3)

    def test_same_job_twice_is_kept_once_with_its_first_search(self):
        jobs, _ = self.run_fetch([page(FIXTURE["data"]), page(FIXTURE["data"][:1])])
        self.assertEqual(len(jobs), 3)
        self.assertTrue(all(j.found_by.endswith("· Germany") for j in jobs))

    def test_pages_until_total(self):
        full = [dict(FIXTURE["data"][0], public_slug=f"job-{i}") for i in range(100)]
        rest = [dict(FIXTURE["data"][0], public_slug="job-100")]
        jobs, calls = self.run_fetch([page(full, total=101), page(rest, total=101)],
                                     cfg={"searches": ["title:SRE"], "places": {"Germany": {"countries": "de"}}})
        self.assertEqual([c["offset"] for c in calls], [0, 100])
        self.assertEqual(len(jobs), 101)

    def test_reposts_can_be_kept(self):
        _, calls = self.run_fetch([], cfg={"exclude_source_types": []})
        self.assertNotIn("source_type_exclude", calls[0])


if __name__ == "__main__":
    unittest.main()
