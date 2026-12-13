import unittest

from yojobs import filter as jobfilter
from yojobs.models import Job
from yojobs.residence import lives_elsewhere

# trimmed from Synthesia's "Director of Cloud Infrastructure" (freehire: remote, Europe)
SYNTHESIA = (
    "Founded in 2017, the company is headquartered in London, with offices and teams across Europe and "
    "the US.\n*Other important info:*\n • Our preference is for this role to based either in-office or "
    "remote in the UK • The salary starts at GBP 200,000 base + stock option plan.")

# trimmed from OpsGuru / Carbon60's "Reliability Architect/Pod Lead" (stapply bamboohr: location "Remote")
CARBON60 = ("How We Work Working model: remote-first within Canada, with periodic travel to customer sites, "
            "team gatherings and AWS and industry events\nCandidates must be legally entitled to work in Canada")

PROFILE = {"onsite_cities": ["Berlin"],
           "remote_regions": ["Germany", "Deutschland", "DACH", "Europe", "European", "EU", "EMEA", "CET",
                              "Worldwide", "Anywhere", "Global"]}


def allowed(phrase):
    return bool(jobfilter._hits(PROFILE["remote_regions"] + PROFILE["onsite_cities"], phrase))


def remote_job(description, location="Remote, Europe"):
    return Job(source="freehire", title="Director of Cloud Infrastructure", company="Synthesia",
               url="https://x", location=location, description=description, remote=True, work_mode="remote")


class LivesElsewhere(unittest.TestCase):
    def test_limited_elsewhere(self):
        for text, place in [(SYNTHESIA, "UK"),
                            ("Candidates must be located in the United States.", "United States"),
                            ("Remote (US only). Competitive salary.", "US"),
                            ("This role is open to applicants based in Canada or Mexico.", "Canada"),
                            ("You will be based in London, with flexible hours.", "London"),
                            ("We are hiring UK-based candidates for this team.", "UK"),
                            ("Applicants need to be residing in Spain or Portugal.", "Spain"),
                            ("This position is remote within LATAM.", "LATAM"),
                            (CARBON60, "Canada"),
                            ("Working model: remote-first within Canada.", "Canada"),
                            ("You must be eligible to work in the United States.", "United States"),
                            ("Applicants must be authorized to work in the U.S.", "U.S."),
                            ("You need to be legally entitled to live and work in the UK.", "UK")]:
            self.assertEqual(lives_elsewhere(text, allowed), place, text)

    def test_allowed_or_no_limit(self):
        for text in ["Fully remote within Europe; quarterly offsites in London.",
                     "Work remotely from anywhere in the world.",
                     "Candidates must be based in the UK or Germany.",
                     "You must be located in a CET-friendly timezone.",
                     "Founded in Paris, we have offices in London, New York and Berlin.",
                     "Headquartered in the US, we are a remote-first team across 30 countries.",
                     "Join us! We build tools that help us and our customers ship faster.",
                     "Experience with US GAAP reporting is a plus.",
                     "You must be able to work US hours.",
                     "You must be eligible to work in the EU.",
                     "Remote-first within Europe; offices in London and Toronto.",
                     "Candidates must be authorised to work in Germany or the UK.",
                     ""]:
            self.assertEqual(lives_elsewhere(text, allowed), "", text)


class PlaceOk(unittest.TestCase):
    def test_remote_europe_label_but_uk_ad_is_out(self):
        self.assertFalse(jobfilter.place_ok(remote_job(SYNTHESIA), PROFILE))

    def test_plain_remote_but_canada_ad_is_out(self):
        self.assertFalse(jobfilter.place_ok(remote_job(CARBON60, location="Remote"), PROFILE))

    def test_remote_europe_without_limit_is_in(self):
        self.assertTrue(jobfilter.place_ok(remote_job("Fully remote across Europe."), PROFILE))

    def test_berlin_location_wins(self):
        self.assertTrue(jobfilter.place_ok(remote_job(SYNTHESIA, location="Berlin, Germany"), PROFILE))

    def test_no_regions_no_check(self):
        # without remote_regions every remote job is fine, as before
        self.assertTrue(jobfilter.place_ok(remote_job(SYNTHESIA), {"onsite_cities": ["Berlin"]}))


if __name__ == "__main__":
    unittest.main()
