import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from yojobs.__main__ import match_report
from yojobs.models import Job
from yojobs.store import Store, copy_of, same_text

# trimmed from Scout24's "Lead Platform Engineer (d/m/f)" (Greenhouse 8129746)
SCOUT24 = (
    "Why Scout24? Scout24 is home of ImmoScout24, Germany's #1 for real estate. With ImmoScout24 we have been "
    "revolutionizing the real estate market in Germany and Austria for more than 25 years. Our goal is to build "
    "a digital ecosystem that brings homeowners, seekers, and agents together. Finding the right home and "
    "property is one of the most important decisions in life. Scout24 product teams own their services from "
    "development through production. Application Platform provides the shared capabilities that hundreds of "
    "engineers across Scout24 and its subsidiaries use to build, release, observe, operate and recover "
    "software. As Technical Lead, you will set the platform's technical direction and continue to build and "
    "operate software.")
# StepStone gives an excerpt only: its own (German) summary plus the ad's benefits section
STEPSTONE_EXCERPT = ("We are a tech company: We work with the latest technical tools and hardware. Why Scout24? "
                     "Scout24 is home of ImmoScout24. Plattform-Entwicklung, AWS, Kubernetes. Skills: AWS, Go")


def job(title, company, description="", source="x", url=None):
    return Job(source, title, company, url or f"https://example.com/{company}/{title}", description=description)


class CopyOf(unittest.TestCase):
    def test_other_company_named_in_the_ad(self):
        copy = job("Lead Platform Engineer (d/m/f)", "ScoutFox24 Vergleichsportale UG (haftungsbeschränkt)",
                   STEPSTONE_EXCERPT, "stepstone")
        self.assertTrue(copy_of(copy, "Scout24 SE", "Lead Platform Engineer (d/m/f)", ""))

    def test_same_text(self):
        copy = job("Lead Platform Engineer", "Jobs4You Recruiting", SCOUT24.replace("Scout24", "our client"))
        self.assertTrue(copy_of(copy, "Scout24 SE", "Lead Platform Engineer (d/m/f)", SCOUT24))

    def test_other_title_is_another_job(self):
        copy = job("Senior Backend Engineer", "ScoutFox24 UG", STEPSTONE_EXCERPT)
        self.assertFalse(copy_of(copy, "Scout24 SE", "Lead Platform Engineer (d/m/f)", SCOUT24))

    def test_group_company_with_a_similar_title_is_another_job(self):
        ad = ("ImmoScout24 is part of Scout24. Scout24 teams use the AI platform; at Scout24 you build agents. "
              "This is a hands-on technical leadership role with no people management responsibilities.")
        self.assertFalse(copy_of(job("Lead AI Platform Engineer (d/m/f)", "ImmoScout24", ad), "Scout24 SE",
                                 "Lead Platform Engineer (d/m/f)", SCOUT24))

    def test_same_company_is_not_a_copy(self):
        self.assertFalse(copy_of(job("Lead Platform Engineer", "Scout24", SCOUT24), "Scout24 SE",
                                 "Lead Platform Engineer", SCOUT24))

    def test_a_tool_named_once_is_not_a_copy(self):
        ad = ("Acme builds logistics software. Acme engineers run Kubernetes on AWS and use Datadog for "
              "observability. At Acme you lead the platform team.")
        self.assertFalse(copy_of(job("Engineering Manager, Platform", "Acme", ad), "Datadog",
                                 "Engineering Manager - Platform", ""))

    def test_own_ad_naming_a_partner_often_is_not_a_copy(self):
        ad = ("Acme is a Google partner. Acme builds on Google Cloud with Google tools; Acme engineers love Acme. "
              "Acme Acme.")
        self.assertFalse(copy_of(job("Head of Platform", "Acme", ad), "Google", "Head of Platform", ""))

    def test_short_texts_never_match_by_text(self):
        self.assertFalse(same_text("Lead Platform Engineer in Berlin", "Lead Platform Engineer in Berlin"))


class SortMatches(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "seen.sqlite")

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def test_copy_of_an_emailed_job(self):
        original = job("Lead Platform Engineer (d/m/f)", "Scout24 SE", SCOUT24, "indeed")
        self.store.mark_seen([original])
        copy = job("Lead Platform Engineer (d/m/f)", "ScoutFox24 Vergleichsportale UG (haftungsbeschränkt)",
                   STEPSTONE_EXCERPT, "stepstone")
        new, outcomes = self.store.sort_matches([copy])
        self.assertEqual(new, [])
        kind, (title, source, extra) = outcomes[0][1], outcomes[0][2]
        self.assertEqual((kind, title, source), ("copy", "Lead Platform Engineer (d/m/f)", "indeed"))
        self.assertTrue(extra.startswith("Scout24 SE|"))
        line = match_report(outcomes)[1]
        self.assertIn("same ad as Scout24 SE's \"Lead Platform Engineer (d/m/f)\" (indeed, sent ", line)
        self.assertIn("1 copy of another company's ad", match_report(outcomes)[-1])

    def test_copy_in_the_same_run(self):
        original = job("Lead Platform Engineer (d/m/f)", "Scout24 SE", SCOUT24, "greenhouse")
        copy = job("Lead Platform Engineer", "ScoutFox24 UG", STEPSTONE_EXCERPT, "stepstone")
        new, outcomes = self.store.sort_matches([original, copy])
        self.assertEqual(new, [original])
        self.assertEqual(outcomes[1][1], "copy")
        self.assertIn("in this run", match_report(outcomes)[2])

    def test_ad_text_is_stored(self):
        self.store.mark_seen([job("Lead Platform Engineer", "Scout24 SE", SCOUT24)])
        self.assertEqual(self.store.db.execute("SELECT ad FROM seen").fetchone()[0], SCOUT24)

    def test_old_database_gets_the_column(self):
        path = Path(self.tmp.name) / "old.sqlite"
        db = sqlite3.connect(str(path))
        db.execute("CREATE TABLE seen (url TEXT PRIMARY KEY, key TEXT NOT NULL, title TEXT, company TEXT, "
                   "source TEXT, first_seen TEXT NOT NULL, found_by TEXT)")
        db.commit()
        db.close()
        store = Store(path)
        self.assertIn("ad", {r[1] for r in store.db.execute("PRAGMA table_info(seen)")})
        store.db.close()


if __name__ == "__main__":
    unittest.main()
