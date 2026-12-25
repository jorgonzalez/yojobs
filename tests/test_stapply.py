import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from yojobs import weekly
from yojobs.sources import stapply

NOW = datetime.now(timezone.utc)
POSTED = (NOW - timedelta(hours=5)).isoformat()
ROWS = [
    {"url": "https://x.bamboohr.com/careers/1", "title": "Platform Engineering Lead", "company": "Acme",
     "location": "Remote", "locations": None, "country_iso": None, "is_remote": True, "workplace_type": "remote",
     "posted_at": POSTED},
    {"url": "https://x.bamboohr.com/careers/2", "title": "Team Lead SRE", "company": "Datalyst",
     "location": "Freiburg, Germany",
     "locations": '[{"label":"Freiburg, Germany"},{"label":"Berlin, Germany","country_iso":"DE"}]',
     "country_iso": "DE", "is_remote": None, "workplace_type": "hybrid", "posted_at": POSTED},
    {"url": "https://x.bamboohr.com/careers/3", "title": "Accountant", "company": "Acme", "location": "Berlin",
     "locations": None, "country_iso": "DE", "is_remote": False, "workplace_type": None, "posted_at": POSTED},
]
COLUMNS = {"url", "title", "company", "location", "locations", "country_iso", "is_remote", "workplace_type",
           "posted_at", "is_stale", "description"}


def manifest(sha="abc"):
    return {"generated_at": "2026-11-20T15:30:00+00:00",
            "by_ats": {"bamboohr": {"parquet": "https://storage.example/bamboohr/jobs.parquet",
                                    "parquet_sha256": sha}}}


class FakeDB:
    def __init__(self, columns=COLUMNS):
        self.cols, self.calls = columns, []

    def columns(self, url):
        return self.cols

    def rows(self, sql, params):
        self.calls.append((sql, params))
        if "description" in sql.split("FROM")[0]:
            return [{"url": u, "description": "We run Kubernetes."} for u in params[0]]
        return ROWS


class FakeState(dict):
    def set(self, name, value):
        self[name] = value


def run(db, state=None, sha="abc", **cfg):
    cfg = dict({"slices": ["bamboohr"], "_db": db, "_state": state if state is not None else FakeState(),
                "_title_ok": lambda j: "Lead" in j.title, "_known": lambda j: False, "_problems": [],
                "_place_get": lambda url: {}}, **cfg)
    with mock.patch.object(stapply, "get_json", return_value=manifest(sha)), mock.patch.object(stapply, "say"), \
            mock.patch.object(stapply, "note"):
        return stapply.fetch(cfg, NOW - timedelta(days=1)), cfg


class Fetch(unittest.TestCase):
    def test_jobs_and_ad_text_only_for_fitting_titles(self):
        db = FakeDB()
        jobs, cfg = run(db)
        self.assertEqual([j.title for j in jobs], ["Platform Engineering Lead", "Team Lead SRE", "Accountant"])
        self.assertEqual([j.has_description for j in jobs], [True, True, False])
        self.assertEqual(db.calls[1][1], [["https://x.bamboohr.com/careers/1", "https://x.bamboohr.com/careers/2"]])
        self.assertEqual({j.source for j in jobs} | {j.found_by for j in jobs}, {"stapply", "bamboohr"})
        self.assertEqual(cfg["_window_start"], NOW - timedelta(days=1))

    def test_fields(self):
        lead, datalyst, other = run(FakeDB())[0]
        self.assertEqual((lead.remote, lead.work_mode), (True, "remote"))
        self.assertEqual((datalyst.location, datalyst.remote), ("Freiburg, Germany; Berlin, Germany", False))
        self.assertIsNone(other.remote)
        self.assertEqual(lead.published.isoformat()[:16], POSTED[:16])

    def test_known_jobs_get_no_ad_text(self):
        db = FakeDB()
        jobs, _ = run(db, _known=lambda j: j.company == "Datalyst")
        self.assertEqual(db.calls[1][1], [["https://x.bamboohr.com/careers/1"]])

    def test_each_snapshot_read_once_then_since_last_read(self):
        state = FakeState()
        run(FakeDB(), state)
        db = FakeDB()
        jobs, cfg = run(db, state)                       # same snapshot: nothing read
        self.assertEqual((jobs, db.calls), ([], []))
        self.assertNotIn("_window_start", cfg)
        state[stapply.DONE_KEY]["bamboohr"]["at"] = (NOW - timedelta(days=30)).isoformat()
        jobs, cfg = run(db, state, sha="new")            # next snapshot: back to the last read, max 7 days
        self.assertEqual(len(jobs), 3)
        self.assertAlmostEqual(cfg["_window_start"].timestamp(), (NOW - timedelta(days=7)).timestamp(), delta=60)
        self.assertEqual(db.calls[0][1], [cfg["_window_start"].strftime("%Y-%m-%d")])
        self.assertEqual(state[stapply.DONE_KEY]["bamboohr"]["sha"], "new")

    def test_missing_columns_become_null(self):
        db = FakeDB(COLUMNS - {"locations", "workplace_type", "is_stale", "description"})
        jobs, _ = run(db)
        sql = db.calls[0][0]
        self.assertIn("NULL AS locations", sql)
        self.assertNotIn("is_stale", sql)
        self.assertEqual(len(db.calls), 1)               # no ad text column: no second query
        self.assertFalse(any(j.has_description for j in jobs))

    def test_failed_slice_is_reported_and_retried(self):
        db = FakeDB(set())
        state = FakeState()
        jobs, cfg = run(db, state)
        self.assertEqual(jobs, [])
        self.assertEqual(cfg["_problems"][0][0], "stapply:bamboohr")
        self.assertNotIn(stapply.DONE_KEY, state)

    def test_unknown_slice(self):
        self.assertEqual(run(FakeDB(), slices=["nope"])[0], [])

    def test_place_filter_in_sql(self):
        db = FakeDB()
        run(db)
        sql = db.calls[0][0]
        for part in ("country_iso = 'DE'", "coalesce(is_remote, false)", "NOT coalesce(is_stale, false)",
                     "posted_at >= ?", "lower(location) LIKE '%remote%'"):
            self.assertIn(part, sql)


    def test_remote_only_in_the_location_text(self):
        job = stapply.to_job({"url": "u", "title": "Platform Lead", "location": "Remote, Germany",
                              "is_remote": None, "workplace_type": None}, "workday")
        self.assertIsNone(job.remote)            # unknown: the filter reads "Remote" in the location
        from yojobs import filter as jf
        self.assertTrue(jf.is_remote(job))


def detail(country, city=None):
    return {"result": {"jobOpening": {"atsLocation": {"country": country, "city": city, "state": None},
                                      "location": {"city": None, "addressCountry": None}}}}


class BambooHRPlace(unittest.TestCase):
    def test_bare_remote_gets_the_country_and_is_then_dropped(self):
        from yojobs import filter as jf
        asked = []
        lead, datalyst, _ = run(FakeDB(), _place_get=lambda url: asked.append(url) or detail("Pakistan"))[0]
        self.assertEqual(asked, ["https://x.bamboohr.com/careers/1/detail"])  # "Freiburg, Germany" isn't asked
        self.assertEqual(lead.location, "Pakistan (Remote)")
        self.assertEqual(datalyst.location, "Freiburg, Germany; Berlin, Germany")
        profile = {"onsite_cities": ["Berlin"], "remote_regions": ["Germany", "Europe"]}
        self.assertFalse(jf.place_ok(lead, profile))

    def test_city_and_unknown(self):
        self.assertEqual(stapply.bamboohr_place("https://a.bamboohr.com/careers/9", lambda u: detail("Germany", "Berlin")),
                         "Berlin, Germany")
        self.assertIsNone(stapply.bamboohr_place("https://a.bamboohr.com/careers/9", lambda u: {}))
        self.assertIsNone(stapply.bamboohr_place("https://jobs.example/9", lambda u: detail("Germany")))

    def test_first_error_stops_the_lookups(self):
        from yojobs.models import Job
        jobs = [Job(source="stapply", title="Lead", company="Acme", url=f"https://a.bamboohr.com/careers/{i}",
                    location="Remote", remote=True) for i in range(3)]
        calls = []

        def get(url):
            calls.append(url)
            raise OSError("HTTP Error 429")
        with mock.patch.object(stapply, "note"):
            self.assertEqual(stapply.fix_bamboohr_places(jobs, get, pause=None), 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual({j.location for j in jobs}, {"Remote"})


class Weekly(unittest.TestCase):
    def test_slices_in_searches_table(self):
        self.assertEqual(weekly.search_labels({"stapply": {"enabled": True, "slices": ["eures"]}}),
                         {"stapply": ["eures"]})
        self.assertEqual(weekly.search_labels({"stapply": {"enabled": True}})["stapply"], stapply.DEFAULT_SLICES)
        self.assertEqual(weekly.search_labels({"stapply": {"enabled": False}}), {})
        self.assertEqual(weekly.search_labels({}), {})


class NoDuckDB(unittest.TestCase):
    def test_clear_error(self):
        with mock.patch.dict("sys.modules", {"duckdb": None}):
            with self.assertRaisesRegex(RuntimeError, "pip install duckdb"):
                stapply.DuckDB()


if __name__ == "__main__":
    unittest.main()
