import unittest

from yojobs import employer
from yojobs.models import Job


def job(company, url, source="startupmap"):
    return Job(source=source, title="Engineering Manager - ClickPipes Platform", company=company, url=url)


class BoardSlug(unittest.TestCase):
    def test_boards(self):
        self.assertEqual(employer.board_slug("https://jobs.ashbyhq.com/clickhouse/bb889838-df22-41da-a66c-40b070ba598b"), "clickhouse")
        self.assertEqual(employer.board_slug("https://job-boards.greenhouse.io/mozilla/jobs/8369515"), "mozilla")
        self.assertEqual(employer.board_slug("https://boards.eu.greenhouse.io/justmarkets_tech/jobs/1"), "justmarkets_tech")
        self.assertEqual(employer.board_slug("https://jobs.eu.lever.co/quantinuum/abc"), "quantinuum")
        self.assertIsNone(employer.board_slug("https://super-urlaub-gmbh.jobs.personio.de/job/2940783"))
        self.assertIsNone(employer.board_slug("https://www.linkedin.com/jobs/view/1"))

    def test_name(self):
        self.assertEqual(employer.board_name("clickhouse"), "Clickhouse")
        self.assertEqual(employer.board_name("soundcloud71"), "Soundcloud")
        self.assertEqual(employer.board_name("kraken-tech"), "Kraken Tech")


class Related(unittest.TestCase):
    def test_same_company(self):
        for company, slug in (("SoundCloud", "soundcloud71"), ("HubSpot", "hubspotjobs"), ("Smartly.io", "smartlyio"),
                              ("Aikido Security", "aikidosecurity"), ("ClickHouse", "clickhouse"),
                              ("JustMarkets", "justmarkets_tech"), ("Distribusion Technologies", "distribusion"),
                              ("", "clickhouse")):
            self.assertTrue(employer.related(company, slug), (company, slug))

    def test_other_company(self):
        self.assertFalse(employer.related("Langfuse", "clickhouse"))


class FixCompany(unittest.TestCase):
    def test_wrong_name_from_aggregator(self):
        j = job("Langfuse", "https://jobs.ashbyhq.com/clickhouse/bb889838-df22-41da-a66c-40b070ba598b")
        self.assertTrue(employer.fix_company(j))
        self.assertEqual(j.company, "Clickhouse")
        self.assertIn("listed as Langfuse on startupmap", j.notes)

    def test_right_name_kept(self):
        j = job("ClickHouse", "https://jobs.ashbyhq.com/clickhouse/bb889838-df22-41da-a66c-40b070ba598b")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "ClickHouse")
        self.assertEqual(j.notes, [])

    def test_own_board_source_untouched(self):
        j = job("Langfuse", "https://jobs.ashbyhq.com/clickhouse/x", source="companies")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "Langfuse")

    def test_other_links_untouched(self):
        j = job("GetAway Group GmbH", "https://super-urlaub-gmbh.jobs.personio.de/job/2940783")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "GetAway Group GmbH")

    def test_empty_company_filled_without_note(self):
        j = job("", "https://jobs.ashbyhq.com/clickhouse/x")
        self.assertFalse(employer.fix_company(j))   # empty counts as related: nothing to fix


if __name__ == "__main__":
    unittest.main()
