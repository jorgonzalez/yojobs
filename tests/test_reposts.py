import sqlite3
import tempfile
import unittest
from pathlib import Path

from yojobs import mailer, reposts
from yojobs.history import History
from yojobs.models import Job
from yojobs.store import Store

ABOUT = ("Acme Mobility runs a marketplace for regional transport and helps travellers find and book trips "
         "online, from search to ticket purchase. We have built a B2B platform that connects hundreds of "
         "transport operators in many countries with large online retailers and travel apps around the "
         "world. As the Engineering Manager for the Infrastructure domain, you will lead the teams "
         "responsible for the foundations that power our products and operations, covering Platform Engineering, "
         "IT, and Information Security. You will professionalise our tech stack, drive complex vendor negotiations "
         "and build transparent roadmaps that clearly showcase your team's impact. ")
OTHER = ("Join our data team to build pipelines and dashboards for our sales organisation. You will work with "
         "analysts and product managers to model revenue, churn and pricing across all markets, write SQL every "
         "day and present findings to leadership in a clear and compelling way, owning the metrics layer end to end. ")


def job(title, url, text, company="Acme Mobility GmbH", source="arbeitnow"):
    return Job(source=source, title=title, company=company, url=url, description=text)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.dir.name) / "db.sqlite")
        History(self.store.db)   # creates the near_misses table, as in a real run
        self.store.db.execute(
            "INSERT INTO near_misses (url, title, company, found_at, reason, description) VALUES (?,?,?,?,?,?)",
            ("https://arbeitnow.example/old", "(Senior) Engineering Manager, Infrastructure (all genders)",
             "Acme Mobility GmbH", "2026-12-06T08:00:00+00:00", "no Kubernetes in the ad", ABOUT))
        self.store.db.commit()

    def tearDown(self):
        self.store.db.close()
        self.dir.cleanup()


class EarlierVersion(Base):
    def test_renamed_ad_found(self):
        new = job("Engineering Manager, Infrastructure & Operations (all genders)", "https://arbeitnow.example/new",
                  ABOUT + "Remote-first.")
        title, url, kind, day = self.store.earlier_version(new)
        self.assertEqual((title, kind, day), ("(Senior) Engineering Manager, Infrastructure (all genders)",
                                              "near miss", "2026-12-06"))

    def test_other_job_same_company_not_found(self):
        self.assertIsNone(self.store.earlier_version(job("Data Analyst", "https://x/1", OTHER * 2)))

    def test_other_company_not_found(self):
        self.assertIsNone(self.store.earlier_version(job("EM Infra", "https://x/2", ABOUT, company="Acme")))

    def test_same_link_or_title_is_not_a_repost(self):
        self.assertIsNone(self.store.earlier_version(
            job("(Senior) Engineering Manager, Infrastructure (all genders)", "https://x/3", ABOUT)))
        self.assertIsNone(self.store.earlier_version(job("Other title", "https://arbeitnow.example/old", ABOUT)))

    def test_emailed_versions_count_too(self):
        old = job("Head of Platform", "https://x/emailed", OTHER * 2, company="Acme")
        self.store.mark_seen([old])
        found = self.store.earlier_version(job("Platform Lead", "https://x/new", OTHER * 2, company="Acme"))
        self.assertEqual(found[0:3], ("Head of Platform", "https://x/emailed", "emailed"))

    def test_no_text_no_match(self):
        self.assertIsNone(self.store.earlier_version(job("EM, Infrastructure & Operations", "https://x/4", "")))


class Mark(Base):
    APPS = [{"company": "Acme Mobility GmbH", "title": "(Senior) Engineering Manager, Infrastructure",
             "url": "https://careers.example/o/senior-em", "applied": "2026-12-07", "status": "interview",
             "updated": "2026-12-16", "stages": [], "notes": "", "found_by": ""}]

    def test_repost_of_an_application_gets_both_lines(self):
        new = job("Engineering Manager, Infrastructure & Operations (all genders)", "https://arbeitnow.example/new",
                  ABOUT + "Remote-first.")
        self.assertEqual(reposts.mark([new], self.store, self.APPS), 1)
        self.assertEqual(new.seen_before, 'was "(Senior) Engineering Manager, Infrastructure (all genders)" · near miss 6 Dec')
        self.assertIn("⚠ you applied 7 Dec (interview)", new.notes)

    def test_application_by_title_only(self):
        new = job("(Senior) Engineering Manager, Infrastructure", "https://elsewhere/1", "")
        reposts.mark([new], self.store, self.APPS)
        self.assertEqual(new.seen_before, "a job you applied to")

    def test_fresh_job_untouched(self):
        new = job("Data Analyst", "https://x/5", OTHER * 2)
        self.assertEqual(reposts.mark([new], self.store, self.APPS), 0)
        self.assertEqual((new.seen_before, new.notes), ("", []))


class LatestApplication(unittest.TestCase):
    def test_applied_twice_shows_the_latest(self):
        from yojobs import applications
        base = {"company": "Acme Mobility GmbH", "title": "(Senior) Engineering Manager, Infrastructure",
                "url": "", "updated": "", "stages": [], "notes": "", "found_by": ""}
        apps = [dict(base, applied="2026-11-06", status="rejected"), dict(base, applied="2026-12-07", status="interview")]
        found = applications.find(apps, job("(Senior) Engineering Manager, Infrastructure", "https://x/9", ""))
        self.assertEqual(found["status"], "interview")


class Email(unittest.TestCase):
    def test_section_last_and_subject(self):
        fresh = Job(source="a", title="Platform Lead", company="Acme", url="https://x/1")
        again = Job(source="a", title="EM Infra & Ops", company="Acme Mobility", url="https://x/2",
                    seen_before='was "EM Infra" · near miss 6 Dec')
        text, body = mailer.render([again, fresh], [])
        self.assertLess(text.index("Platform Lead"), text.index(mailer.AGAIN_HEADING))
        self.assertLess(text.index(mailer.AGAIN_HEADING), text.index("EM Infra & Ops"))
        self.assertIn('seen before: was "EM Infra" · near miss 6 Dec', text)
        self.assertIn("↻ was &quot;EM Infra&quot;", body)
        sent = {}
        orig = mailer.deliver
        mailer.deliver = lambda cfg, subject, t, h: sent.update(subject=subject)
        try:
            mailer.send({}, [again, fresh], [])
            self.assertEqual(sent["subject"], "yojobs: 1 new job + 1 seen before — Platform Lead")
            mailer.send({}, [again], [])
            self.assertEqual(sent["subject"], "yojobs: 1 job you've seen before — EM Infra & Ops")
        finally:
            mailer.deliver = orig

    def test_no_heading_without_reposts(self):
        text, body = mailer.render([Job(source="a", title="T", company="C", url="u")], [])
        self.assertNotIn(mailer.AGAIN_HEADING, text)


if __name__ == "__main__":
    unittest.main()
