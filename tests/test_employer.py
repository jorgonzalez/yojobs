import unittest

from yojobs import employer
from yojobs.models import Job


def job(company, url, source="startupmap"):
    return Job(source=source, title="Platform Engineering Manager", company=company, url=url)


class BoardSlug(unittest.TestCase):
    def test_boards(self):
        self.assertEqual(employer.board_slug("https://jobs.ashbyhq.com/dataforge/00000000-0000-4000-8000-000000000001"), "dataforge")
        self.assertEqual(employer.board_slug("https://job-boards.greenhouse.io/hooli/jobs/1234567"), "hooli")
        self.assertEqual(employer.board_slug("https://boards.eu.greenhouse.io/tradenest_tech/jobs/1"), "tradenest_tech")
        self.assertEqual(employer.board_slug("https://jobs.eu.lever.co/quantinuum/abc"), "quantinuum")
        self.assertIsNone(employer.board_slug("https://super-urlaub-gmbh.jobs.personio.de/job/2940783"))
        self.assertIsNone(employer.board_slug("https://www.linkedin.com/jobs/view/1"))

    def test_name(self):
        self.assertEqual(employer.board_name("dataforge"), "Dataforge")
        self.assertEqual(employer.board_name("soundcloud71"), "Soundcloud")
        self.assertEqual(employer.board_name("kraken-tech"), "Kraken Tech")


class Related(unittest.TestCase):
    def test_same_company(self):
        for company, slug in (("SoundCloud", "soundcloud71"), ("HubSpot", "hubspotjobs"), ("Smartly.io", "smartlyio"),
                              ("Aikido Security", "aikidosecurity"), ("DataForge", "dataforge"),
                              ("TradeNest", "tradenest_tech"), ("Routeway Technologies", "routeway"),
                              ("", "dataforge")):
            self.assertTrue(employer.related(company, slug), (company, slug))

    def test_other_company(self):
        self.assertFalse(employer.related("Langfuse", "dataforge"))


class FixCompany(unittest.TestCase):
    def test_wrong_name_from_aggregator(self):
        j = job("Langfuse", "https://jobs.ashbyhq.com/dataforge/00000000-0000-4000-8000-000000000001")
        self.assertTrue(employer.fix_company(j))
        self.assertEqual(j.company, "Dataforge")
        self.assertIn("listed as Langfuse on startupmap", j.notes)

    def test_right_name_kept(self):
        j = job("DataForge", "https://jobs.ashbyhq.com/dataforge/00000000-0000-4000-8000-000000000001")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "DataForge")
        self.assertEqual(j.notes, [])

    def test_own_board_source_untouched(self):
        j = job("Langfuse", "https://jobs.ashbyhq.com/dataforge/x", source="companies")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "Langfuse")

    def test_other_links_untouched(self):
        j = job("GetAway Group GmbH", "https://super-urlaub-gmbh.jobs.personio.de/job/2940783")
        self.assertFalse(employer.fix_company(j))
        self.assertEqual(j.company, "GetAway Group GmbH")

    def test_empty_company_filled_without_note(self):
        j = job("", "https://jobs.ashbyhq.com/dataforge/x")
        self.assertFalse(employer.fix_company(j))   # empty counts as related: nothing to fix


if __name__ == "__main__":
    unittest.main()
