import tempfile
import unittest
from datetime import date
from pathlib import Path

import yaml

from yojobs import applications as ap
from yojobs import weekly
from yojobs.__main__ import main
from yojobs.history import History
from yojobs.models import Job
from yojobs.store import Store

CFG = {"applications": [
    {"company": "Globex", "title": "Site Reliability Engineering (SRE) Team Lead",
     "url": "https://globex.example/jobs/sre-lead", "applied": date(2026, 12, 2), "status": "applied",
     "updated": date(2026, 12, 2)},
    {"company": "Initech", "title": "Group engineering manager of SRE & Observability",
     "applied": "2026-11-20", "status": "rejected", "updated": "2026-12-03"},
    {"company": "Acme GmbH", "title": "Platform Team Lead", "applied": "2026-12-08", "status": "Interview"},
]}


def job(title, company, url="https://other"):
    return Job(source="x", title=title, company=company, url=url)


class Entries(unittest.TestCase):
    def test_normalized(self):
        apps = ap.entries(CFG)
        self.assertEqual(apps[0]["applied"], "2026-12-02")         # YAML dates become strings
        self.assertEqual(apps[2]["status"], "interview")
        self.assertEqual(apps[2]["updated"], "2026-12-08")         # defaults to the applied date
        self.assertEqual(ap.entries({}), [])

    def test_find_by_link_or_company_and_title(self):
        apps = ap.entries(CFG)
        self.assertIs(ap.find(apps, job("Anything", "Someone", "https://globex.example/jobs/sre-lead")), apps[0])
        self.assertIs(ap.find(apps, job("SRE Team Lead (m/f/d)", "Globex GmbH")), None)  # too different
        self.assertIs(ap.find(apps, job("Site Reliability Engineering (SRE) Team Lead", "GLOBEX")), apps[0])
        self.assertIs(ap.find(apps, job("Platform Team Lead - Remote", "Acme")), apps[2])
        self.assertIsNone(ap.find(apps, job("Data Team Lead", "Acme")))

    def test_note(self):
        apps = ap.entries(CFG)
        self.assertEqual(ap.note_for(apps[0]), "you applied 2 Dec")
        self.assertEqual(ap.note_for(apps[1]), "you applied 20 Nov (rejected)")

    def test_overview_and_follow_up(self):
        o = ap.overview(ap.entries(CFG), today=date(2026, 12, 14))
        self.assertEqual([a["company"] for a in o["open"]], ["Globex", "Acme GmbH"])
        self.assertEqual((o["open"][0]["days_quiet"], o["open"][0]["follow_up"]), (12, True))
        self.assertEqual((o["open"][1]["days_quiet"], o["open"][1]["follow_up"]), (6, False))
        self.assertEqual(o["closed"], {"rejected": 1})


class File(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "applications.yaml"

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_then_status(self):
        ap.add(self.path, "Acme", "Platform Team Lead", "https://acme/1", today=date(2026, 12, 2))
        again = ap.add(self.path, "", "", "https://acme/1")                 # same link: kept, not doubled
        self.assertEqual(again["applied"], "2026-12-02")
        ap.set_status(self.path, "https://acme/1", "Interview", today=date(2026, 12, 9))
        data = yaml.safe_load(self.path.read_text())["applications"]
        self.assertEqual(len(data), 1)
        self.assertEqual((data[0]["status"], data[0]["updated"]), ("interview", "2026-12-09"))
        self.assertTrue(self.path.read_text().startswith("# Your job applications"))

    def test_errors(self):
        with self.assertRaises(ap.ApplicationsError):
            ap.add(self.path, "", "", "https://unknown")
        ap.add(self.path, "Acme", "Platform Team Lead", "https://acme/1")
        with self.assertRaises(ap.ApplicationsError):
            ap.set_status(self.path, "https://acme/1", "ghosted")
        with self.assertRaises(ap.ApplicationsError):
            ap.set_status(self.path, "https://nope", "rejected")
        self.assertEqual(ap.set_status(self.path, "acme gmbh", "rejected")["status"], "rejected")  # by company

    def test_needs_config_folder(self):
        with self.assertRaises(ap.ApplicationsError):
            ap.file_path(self.path)


class Cli(unittest.TestCase):
    def test_applied_uses_yojobs_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "settings.yaml").write_text(f"database: {root / 'db.sqlite'}\n")
            store = Store(root / "db.sqlite")
            store.mark_seen([job("Platform Team Lead", "Acme GmbH", "https://acme/1")])
            store.db.close()
            self.assertEqual(main(["--config", str(root / "config"), "--applied", "https://acme/1"]), 0)
            saved = yaml.safe_load((root / "config" / "applications.yaml").read_text())["applications"][0]
            self.assertEqual((saved["company"], saved["title"], saved["status"]),
                             ("Acme GmbH", "Platform Team Lead", "applied"))
            self.assertEqual(main(["--config", str(root / "config"), "--set-status", "https://acme/1", "rejected"]), 0)
            self.assertEqual(main(["--config", str(root / "config"), "--applied", "https://unknown"]), 1)


class Weekly(unittest.TestCase):
    def test_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite")
            o = ap.overview(ap.entries(CFG), today=date(2026, 12, 14))
            subject, text, body, _ = weekly.build(History(store.db), {}, apps=o)
            without = weekly.build(History(store.db), {})[1]
            store.db.close()
        self.assertIn("1 to follow up", subject)
        self.assertIn("Open applications (2) (also 1 rejected):", text)
        self.assertIn("Globex — Site Reliability Engineering (SRE) Team Lead: applied since 2 Dec, "
                      "12 days without news — follow up?", text)
        self.assertIn('<a href="https://globex.example/jobs/sre-lead">', body)
        self.assertNotIn("Open applications", without)


if __name__ == "__main__":
    unittest.main()


STAGED = {"applications": [
    {"company": "Umbrella Technologies", "title": "Lead Tech SRE", "applied": "2026-11-02", "status": "rejected",
     "updated": "2026-11-20", "stages": ["2026-11-20 rejection", "2026-11-02 application received",
                                         {"date": date(2026, 11, 10), "stage": "interview invite"}]},
    {"company": "Hooli", "title": "DevOps Chapter Lead", "applied": "2026-11-03", "status": "rejected",
     "stages": ["2026-11-03 rejection"]},
    {"company": "Globex", "title": "SRE Team Lead", "applied": "2026-12-02", "status": "applied"},
    {"company": "Acme", "title": "Platform Lead", "applied": "2026-12-08", "status": "interview",
     "updated": "2026-12-10", "stages": ["2026-12-10 recruiter call"]},
]}


class Stages(unittest.TestCase):
    def test_parsed_and_sorted(self):
        apps = ap.entries(STAGED)
        self.assertEqual(apps[0]["stages"], ["2026-11-02 application received", "2026-11-10 interview invite",
                                             "2026-11-20 rejection"])
        self.assertEqual(ap.last_stage(apps[0]), "rejection (20 Nov)")
        self.assertEqual(ap.last_stage(apps[2]), "applied")                  # no stages: the status

    def test_interviewed(self):
        apps = ap.entries(STAGED)
        self.assertEqual([ap.interviewed(a) for a in apps], [True, False, False, True])

    def test_summary_and_report(self):
        apps = ap.entries(STAGED)
        s = ap.summary(apps, today=date(2026, 12, 14))
        self.assertEqual(ap.summary_line(s),
                         "Since 2 Nov: 4 applications — 1 applied, 1 interview, 2 rejected (1 to follow up)")
        self.assertEqual(ap.interview_line(s), "Reached an interview or more: 2 of 4 (50%)")
        lines = ap.report(apps, today=date(2026, 12, 14))
        self.assertTrue(lines[3].startswith("applied"))
        self.assertIn("Umbrella Technologies", lines[4])
        self.assertIn("rejection (20 Nov)", lines[4])
        self.assertEqual(ap.report([]), ["No applications recorded yet"])

    def test_status_change_adds_a_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "applications.yaml"
            ap.add(path, "Acme", "Platform Lead", "https://acme/1", today=date(2026, 12, 2))
            ap.set_status(path, "https://acme/1", "interview", today=date(2026, 12, 9))
            saved = yaml.safe_load(path.read_text())["applications"][0]
        self.assertEqual(saved["stages"], ["2026-12-02 applied", "2026-12-09 interview"])

    def test_weekly_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite")
            apps = ap.entries(STAGED)
            _, text, body, _ = weekly.build(History(store.db), {}, apps=ap.overview(apps, date(2026, 12, 14)),
                                            apps_summary=ap.summary(apps, date(2026, 12, 14)))
            store.db.close()
        self.assertIn("Since 2 Nov: 4 applications — 1 applied, 1 interview, 2 rejected", text)
        self.assertIn("Reached an interview or more: 2 of 4 (50%)", text)
        self.assertIn("<h3", body)
        self.assertIn("Reached an interview or more", body)


class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "applications.yaml"
        ap.write_file(self.path, ap.entries({"applications": [
            {"company": "Globex", "title": "SRE Lead", "applied": "2026-10-01", "status": "applied"},
            {"company": "Initech", "title": "Platform Lead", "applied": "2026-10-01", "status": "interview",
             "stages": ["2026-10-01 applied", "2026-12-01 I replied"]},
            {"company": "Hooli", "title": "Head of Cloud", "applied": "2026-10-01", "status": "offer"},
            {"company": "Acme GmbH", "title": "DevOps Lead", "applied": "2026-10-01", "status": "rejected"},
        ]}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_quiet_open_ones_are_archived_with_a_reason(self):
        done = ap.archive(self.path, 45, today=date(2026, 12, 21))
        self.assertEqual([a["company"] for a in done], ["Globex"])  # a new stage is news; offers stay
        apps = {a["company"]: a for a in ap.read_file(self.path)}
        self.assertEqual(apps["Globex"]["status"], "no answer")
        self.assertEqual(apps["Globex"]["stages"][-1], "2026-12-21 archived: no news for 45 days")
        self.assertEqual((apps["Initech"]["status"], apps["Hooli"]["status"]), ("interview", "offer"))
        self.assertEqual(ap.archive(self.path, 45, today=date(2026, 12, 21)), [])  # once

    def test_off_and_config(self):
        self.assertEqual(ap.archive(self.path, 0, today=date(2026, 12, 21)), [])
        self.assertEqual(ap.archive_days({}), 45)
        self.assertEqual(ap.archive_days({"archive_applications_days": 0}), 0)
        self.assertEqual(ap.archive_days({"archive_applications_days": "x"}), 45)

    def test_weekly_lists_the_archived(self):
        ap.archive(self.path, 45, today=date(2026, 12, 21))
        o = ap.overview(ap.read_file(self.path), today=date(2026, 12, 23))
        self.assertEqual([a["company"] for a in o["archived"]], ["Globex"])
        self.assertEqual(ap.overview(ap.read_file(self.path), today=date(2026, 12, 30))["archived"], [])

    def test_follow_up_counts_a_new_stage_as_news(self):
        o = ap.overview(ap.read_file(self.path), today=date(2026, 12, 5))
        initech = next(a for a in o["open"] if a["company"] == "Initech")
        self.assertEqual((initech["days_quiet"], initech["follow_up"]), (4, False))


class WeeklyArchived(unittest.TestCase):
    def test_listed(self):
        apps = ap.entries({"applications": [
            {"company": "Globex", "title": "SRE Lead", "url": "https://globex.example/sre", "applied": "2026-10-01",
             "status": "no answer", "stages": ["2026-12-20 archived: no news for 45 days"]}]})
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite")
            _, text, body, _ = weekly.build(History(store.db), {}, apps=ap.overview(apps, today=date(2026, 12, 21)))
            store.db.close()
        self.assertIn("Archived this week (1)", text)
        self.assertIn("Globex — SRE Lead: archived: no news for 45 days", text)
        self.assertIn('<a href="https://globex.example/sre">Globex — SRE Lead</a>: archived: no news for 45 days', body)
