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

    def test_applied_alone_is_not_seen_before(self):
        new = job("(Senior) Engineering Manager, Infrastructure", "https://elsewhere/1", "")
        self.assertEqual(reposts.mark([new], self.store, self.APPS), 0)
        self.assertEqual(new.seen_before, "")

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


def application(status="rejected", updated="2026-03-02", title="Engineering Manager, Infrastructure"):
    return {"company": "Acme Mobility", "title": title, "url": "", "applied": "2026-02-20", "status": status,
            "updated": updated, "stages": [], "notes": ""}


class ChangedAd(Base):
    URL = "https://boards.example/acme/1"

    def sent(self, text, title="Engineering Manager, Infrastructure"):
        j = job(title, self.URL, text, source="companies")
        return [(j, "sent", (j.title, "companies", "2026-02-04T08:00:00+00:00"))]

    def test_saved_without_text_gets_it_quietly(self):
        self.store.mark_seen([job("Engineering Manager, Infrastructure", self.URL, "", source="companies")])
        self.assertEqual(reposts.again(self.sent(ABOUT), [], self.store, []), [])
        self.assertEqual(self.store.db.execute("SELECT ad FROM seen").fetchone()[0], ABOUT)

    def test_small_edit_is_not_a_change(self):
        self.store.mark_seen([job("Engineering Manager, Infrastructure", self.URL, ABOUT, source="companies")])
        out = reposts.again(self.sent(ABOUT.replace("many countries", "40 countries")), [], self.store, [])
        self.assertEqual(out, [])

    def test_rewritten_ad_comes_back_once(self):
        self.store.mark_seen([job("Engineering Manager, Infrastructure", self.URL, ABOUT, source="companies")])
        outcomes = self.sent(ABOUT[:300] + OTHER * 3, title="Engineering Manager, Platform")
        out = reposts.again(outcomes, [], self.store, [])
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].seen_before.startswith("ad changed since it was emailed"))
        self.assertIn('(was "Engineering Manager, Infrastructure")', out[0].seen_before)
        self.store.mark_seen(out)                                 # emailed: the new text is the reference now
        self.assertEqual(reposts.again(outcomes, [], self.store, []), [])


class Retitled(Base):
    def emailed(self, title, url="https://jobs.example/acme/1", source="startupmap"):
        self.store.mark_seen([job(title, url, "", source=source)])

    def sent(self, title, url="https://remote.example/9"):
        j = job(title, url, "", source="remotejobs")
        return [(j, "sent", ("", "", ""))]

    def test_new_title_comes_back_once_with_the_application(self):
        self.emailed("Director of Platform Engineering [gn] - Data Platform")
        outcomes = self.sent("Platform Engineering Lead [gn] - Data Platform")
        out = reposts.again(outcomes, [], self.store, [application(title="Director of Platform Engineering")])
        self.assertEqual(len(out), 1)
        self.assertRegex(out[0].seen_before,
                         r'^title changed since it was emailed \d+ \w+ \(was "Director of Platform Engineering')
        self.assertIn("⚠ you applied 20 Feb (rejected)", out[0].notes)
        self.store.mark_seen(out)
        self.assertEqual(reposts.again(self.sent("Platform Engineering Lead [gn] - Data Platform"), [],
                                       self.store, []), [])

    def test_same_title_written_differently_is_not_a_change(self):
        self.emailed("Head of Engineering, Platform (f/m/d)")
        self.assertEqual(reposts.again(self.sent("Head Of Engineering Platform"), [], self.store, []), [])

    def test_applied_and_still_listed_is_not_enough(self):
        stale = [job("Engineering Manager - Infrastructure (Remote)", "https://boards.example/acme/2", ABOUT,
                     source="companies")]
        self.assertEqual(reposts.again([], stale, self.store, [application()]), [])
