import unittest

from yojobs import filter as jobfilter
from yojobs.models import Job
from yojobs.workmode import office_required, remote_offered

# trimmed from JustMarkets' "Group engineering manager of SRE & Observability" (location "Europe",
# no work mode): the benefits list is flattened into one line
JUSTMARKETS = ("We offer 20 paid vacation days per year 10 paid sick leave days per year Public holidays as per "
               "the company's approved Public holiday list Medical insurance Opportunity to work remotely "
               "Professional education budget Language learning budget")

# trimmed from Finom's "Engineering Manager" (Greenhouse EU: location "Germany", no work mode)
FINOM = ("Finom is a European tech startup headquartered in Amsterdam. Embark on this exciting journey with "
         "us and enjoy the flexibility of traveling and working remotely or in a hybrid model across Europe. "
         "Become a stock options holder.")

PROFILE = {"onsite_cities": ["Berlin"],
           "remote_regions": ["Germany", "Deutschland", "DACH", "Europe", "European", "EU", "EMEA", "CET",
                              "Worldwide", "Anywhere", "Global"]}


def job(description, location="Germany", remote=None, work_mode=""):
    return Job(source="companies", title="Engineering Manager", company="Finom", url="https://x",
               location=location, description=description, remote=remote, work_mode=work_mode)


class RemoteOffered(unittest.TestCase):
    def test_offers(self):
        for text in [FINOM, JUSTMARKETS,
                     "This is a fully remote position within the EU.",
                     "We are a remote-first company.",
                     "The role can be done remotely from Germany.",
                     "Work from anywhere in Europe.",
                     "Die Stelle ist 100% remote."]:
            self.assertTrue(remote_offered(text), text)

    def test_partial_or_absent(self):
        for text in ["You can work remotely 2 days a week.",
                     "Occasionally work remotely when needed.",
                     "Benefits: gym budget, work remotely up to 3 days per week, free lunch.",
                     "Hybrid: some days remote, some days in our Hamburg office.",
                     "Our remote-friendly team spans five offices.",
                     "Experience leading remote teams.",
                     ""]:
            self.assertFalse(remote_offered(text), text)

    def test_remotely_or_hybrid_is_not_an_office_requirement(self):
        self.assertFalse(office_required(FINOM))


class PlaceOk(unittest.TestCase):
    def test_finom_is_in(self):
        self.assertTrue(jobfilter.place_ok(job(FINOM), PROFILE))

    def test_justmarkets_europe_is_in(self):
        self.assertTrue(jobfilter.place_ok(job(JUSTMARKETS, location="Europe"), PROFILE))

    def test_country_without_remote_offer_stays_out(self):
        self.assertFalse(jobfilter.place_ok(job("Join our team in Munich."), PROFILE))

    def test_city_location_stays_an_office_job(self):
        self.assertFalse(jobfilter.place_ok(job(FINOM, location="Hamburg, Germany"), PROFILE))

    def test_source_label_wins(self):
        self.assertFalse(jobfilter.place_ok(job(FINOM, remote=False, work_mode="onsite"), PROFILE))

    def test_country_outside_regions_stays_out(self):
        self.assertFalse(jobfilter.place_ok(job(FINOM, location="United Kingdom"), PROFILE))

    def test_region_only(self):
        regions = PROFILE["remote_regions"]
        self.assertTrue(jobfilter.region_only("Germany", regions))
        self.assertTrue(jobfilter.region_only("EU / EMEA", regions))
        self.assertFalse(jobfilter.region_only("Hamburg, Germany", regions))
        self.assertFalse(jobfilter.region_only("", regions))


if __name__ == "__main__":
    unittest.main()
