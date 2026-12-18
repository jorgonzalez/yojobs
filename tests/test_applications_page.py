import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from yojobs import applications as ap
from yojobs import applications_page as page
from yojobs.__main__ import main
from yojobs.history import History
from yojobs.models import Job
from yojobs.store import Store

APPS = ap.entries({"applications": [
    {"company": "Vandelay", "title": "Team Lead - Site Reliability Engineering (m/f/d)", "applied": "2026-11-17",
     "status": "interview", "stages": ["2026-11-17 application received", "2026-11-19 interview round 1"]},
    {"company": "Initrode", "title": "Platform Team Lead", "applied": "2026-11-26", "status": "applied"},
    {"company": "Pied Piper", "title": "Engineering Manager <Cloud & Security>", "applied": "2026-11-06",
     "status": "rejected", "notes": "out after the assessment"},
    {"company": "Soylent", "title": "EM Platform", "applied": "2026-12-08", "found_by": "outside"},
    {"company": "Wonka", "title": "", "url": "https://jobs.example/wonka/1", "applied": "2026-12-02"},
]})
SEEN = [
    ("https://li/1", "Vandelay", "Team Lead - Site Reliability Engineering (m/f/d) in Berlin or Freiburg",
     "2026-11-17T08:00:00+00:00", "linkedin"),
    ("https://h/2", "Initrode", "Integration Team Lead", "2026-11-16T08:00:00+00:00", "himalayas"),
    ("https://c/3", "Soylent", "EM Platform", "2026-12-08T08:00:00+00:00", "companies"),
    ("https://jobs.example/wonka/1", "Wonka", "SWE Manager", "2026-12-05T08:00:00+00:00", "companies"),
]


class FoundBy(unittest.TestCase):
    def test_guess(self):
        by = {a["company"]: page.found_by(a, SEEN)[0] for a in APPS}
        self.assertEqual(by["Vandelay"], "yojobs")          # similar title, same day
        self.assertEqual(by["Initrode"], "outside")        # another role at the same company
        self.assertEqual(by["Soylent"], "outside")         # found_by in the file wins
        self.assertEqual(by["Wonka"], "outside")       # same link, but emailed after you applied
        self.assertEqual(page.found_by(APPS[2], SEEN), ("outside", "before yojobs' first record (16 Nov)"))
        self.assertEqual(page.found_by(APPS[0], SEEN)[1], "emailed 17 Nov (linkedin)")

    def test_no_records(self):
        self.assertEqual(page.found_by(APPS[0], []), ("outside", ""))


class Records(unittest.TestCase):
    def test_weekly_near_misses_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite")
            History(store.db)
            store.db.executemany(
                "INSERT INTO near_misses (url, key, title, company, source, reason, found_at, digested_at) "
                "VALUES (?, '', ?, ?, ?, 'no Kubernetes in the ad', ?, ?)",
                [("https://rr/1", "Senior Engineering Manager, Infrastructure", "Acme Mobility GmbH",
                  "remoterocketship", "2026-11-23T07:00:00+00:00", "2026-11-23T08:00:00+00:00"),
                 ("https://rr/2", "Not listed yet", "Other", "linkedin", "2026-12-01T07:00:00+00:00", None)])
            rows = page.records(store.db)
            store.db.close()
        self.assertEqual(len(rows), 1)
        app = ap.entries({"applications": [{"company": "Acme Mobility GmbH", "applied": "2026-12-07",
                                            "title": "(Senior) Engineering Manager, Infrastructure"}]})[0]
        self.assertEqual(page.found_by(app, rows), ("yojobs", "emailed 23 Nov (weekly near miss, remoterocketship)"))


class Page(unittest.TestCase):
    def test_content(self):
        out = page.page(APPS, SEEN, today=date(2026, 12, 15))
        self.assertIn("5 applications", out)
        self.assertIn("1 found through yojobs, 4 outside it", out)
        self.assertIn("&lt;Cloud &amp; Security&gt;", out)            # escaped
        self.assertIn("<li>2026-11-19 interview round 1</li>", out)    # every stage
        self.assertIn("19 days, no answer", out)                      # Initrode
        self.assertIn("(role unknown)", out)
        self.assertLess(out.index("Pied Piper"), out.index("Vandelay"))         # oldest first

    def test_sort_keys(self):
        out = page.page(APPS, SEEN, today=date(2026, 12, 15))
        self.assertIn('<td class=date data-sort="2026-11-17">', out)   # ISO dates sort right
        self.assertIn('<td data-sort="1"><span class="badge interview">', out)  # pipeline order
        self.assertIn('<td data-sort="2"><ol>', out)                   # number of stages
        self.assertIn('<th data-type=num>#</th>', out)
        self.assertIn("addEventListener", out)

    def test_empty(self):
        self.assertIn("No applications recorded yet", page.page([], []))


class Cli(unittest.TestCase):
    def test_off_without_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "settings.yaml").write_text(f"database: {root / 'db.sqlite'}\n")
            with mock.patch("webbrowser.open") as opened, mock.patch("sys.stdout") as out:
                self.assertEqual(main(["--config", str(root / "config"), "--applications", "--html"]), 0)
            self.assertIn("tracking is off", "".join(c.args[0] for c in out.write.call_args_list))
            self.assertFalse((root / "config" / "applications.yaml").exists())
            self.assertFalse((root / "config" / "applications.html").exists())
            opened.assert_not_called()

    def test_example_is_not_active(self):
        root = Path(__file__).resolve().parents[1] / "config.example"
        self.assertFalse((root / "applications.yaml").exists())        # cp -R config.example config: still off
        self.assertTrue((root / "optional" / "applications.yaml").exists())

    def test_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "settings.yaml").write_text(f"database: {root / 'db.sqlite'}\n")
            (root / "config" / "applications.yaml").write_text(
                "applications:\n- company: Acme\n  title: Platform Team Lead\n  applied: 2026-12-01\n")
            store = Store(root / "db.sqlite")
            store.mark_seen([Job(source="x", title="Platform Team Lead", company="Acme", url="https://acme/1")])
            store.db.close()
            with mock.patch("webbrowser.open") as opened:
                self.assertEqual(main(["--config", str(root / "config"), "--applications", "--html"]), 0)
            out = root / "config" / "applications.html"
            self.assertIn("Platform Team Lead", out.read_text())
            opened.assert_called_once_with(out.resolve().as_uri())


if __name__ == "__main__":
    unittest.main()
