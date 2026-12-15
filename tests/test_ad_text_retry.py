"""LinkedIn jobs whose page LinkedIn refused (429): ad text from freehire, and near misses kept
only for "ad text not available" are opened again later (the Digis "Lead DevOps Engineer" case)."""
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from yojobs.filter import NO_AD_TEXT
from yojobs.history import History, RETRY_DAYS
from yojobs.models import Job
from yojobs.sources import freehire, linkedin

LI = "https://www.linkedin.com/jobs/view/4498134915"
SLUG = "lead-devops-engineer-digis-a-fiverr-company-nyse-fvrr-ehjmnjq5"
AD = "<p>Lead and mentor the DevOps team. Manage Kubernetes environments on GCP.</p>"


def fake_get(known=True, fail=False):
    calls = []

    def get(url, params=None):
        calls.append((url, params))
        if fail:
            raise OSError("down")
        if url == freehire.FIND:
            return {"data": {"public_slug": SLUG} if known and params["url"] == LI else None}
        if url == freehire.JOB.format(SLUG):
            return {"data": {"title": "Lead DevOps Engineer", "description": AD}}
        raise AssertionError(url)
    get.calls = calls
    return get


def job(url=LI, description=""):
    return Job(source="linkedin", title="Lead DevOps Engineer", company="Digis", url=url,
               location="Berlin, Germany", description=description)


class FreehireAdText(unittest.TestCase):
    def test_found(self):
        get = fake_get()
        text = freehire.ad_text(LI, get=get, pause=0)
        self.assertIn("Manage Kubernetes environments", text)
        self.assertNotIn("<p>", text)
        self.assertEqual(get.calls[0], (freehire.FIND, {"url": LI}))
        self.assertEqual(len(get.calls), 2)

    def test_unknown_link_is_one_request(self):
        get = fake_get(known=False)
        self.assertEqual(freehire.ad_text(LI, get=get, pause=0), "")
        self.assertEqual(len(get.calls), 1)

    def test_error_is_empty(self):
        self.assertEqual(freehire.ad_text(LI, get=fake_get(fail=True), pause=0), "")


class LinkedInFallback(unittest.TestCase):
    def test_fills_missing_text_up_to_the_limit(self):
        texts = {LI: "Kubernetes on GCP"}
        jobs = [job(), job("https://www.linkedin.com/jobs/view/2"), job("https://www.linkedin.com/jobs/view/3")]
        asked = []

        def ad_text(url):
            asked.append(url)
            return texts.get(url, "")
        self.assertEqual(linkedin.fill_from_freehire(jobs, limit=2, ad_text=ad_text), 1)
        self.assertEqual(jobs[0].description, "Kubernetes on GCP")
        self.assertIn("ad text from freehire (LinkedIn refused the page)", jobs[0].source_notes)
        self.assertEqual(jobs[1].description, "")
        self.assertEqual(len(asked), 2)                       # limit
        self.assertEqual(linkedin.fill_from_freehire([], ad_text=ad_text), 0)


class NearMissRetry(unittest.TestCase):
    def setUp(self):
        self.h = History(sqlite3.connect(":memory:"))

    def age(self, url, days):
        when = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        self.h.db.execute("UPDATE near_misses SET found_at = ? WHERE url = ?", (when, url))

    def test_no_ad_text_is_opened_again_for_a_while(self):
        self.h.add_near_misses([(job(), NO_AD_TEXT), (job("https://x/2"), "no Kubernetes in the ad")])
        self.assertFalse(self.h.known_near_miss(LI))             # retried
        self.assertTrue(self.h.known_near_miss("https://x/2"))   # judged: not reopened
        self.age(LI, RETRY_DAYS + 1)
        self.assertTrue(self.h.known_near_miss(LI))              # gave up

    def test_real_reason_replaces_missing_text(self):
        self.h.add_near_misses([(job(), NO_AD_TEXT)])
        self.h.db.execute("UPDATE near_misses SET digested_at = 'x' WHERE url = ?", (LI,))
        self.h.add_near_misses([(job(description="ad"), "no Kubernetes in the ad")])
        row = self.h.db.execute("SELECT reason, description, digested_at FROM near_misses WHERE url = ?", (LI,)).fetchone()
        self.assertEqual(row, ("no Kubernetes in the ad", "ad", "x"))
        self.h.add_near_misses([(job(), NO_AD_TEXT)])           # never back to "not available"
        self.assertEqual(self.h.db.execute("SELECT reason FROM near_misses").fetchone()[0], "no Kubernetes in the ad")


if __name__ == "__main__":
    unittest.main()
