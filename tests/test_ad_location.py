import unittest

from yojobs import filter as jobfilter
from yojobs.models import Job

# trimmed from ORBITEX's "Engineering Manager - Platform Engineering" (Ashby: location "Tampere", hybrid)
ORBITEX = ("ROLE HIGHLIGHTS\n\n - Title: Engineering Manager\n\n - Department: Platform & Release Engineering\n\n"
         " - Location: Tampere, Finland / Berlin, Germany\n\n - Reports to: Director of Platform & Release Engineering\n\n"
         " - Workplace model: Hybrid\n")

PROFILE = {"onsite_cities": ["Berlin"], "remote_regions": ["Germany", "Europe", "EU"]}


def job(description, location="Tampere", remote=False, work_mode="hybrid"):
    return Job(source="companies", title="Engineering Manager - Platform Engineering", company="ORBITEX",
               url="https://x", location=location, description=description, remote=remote, work_mode=work_mode)


class AdLocations(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(jobfilter.ad_locations(ORBITEX), ["Tampere, Finland / Berlin, Germany"])
        self.assertEqual(jobfilter.ad_locations("Standort: Berlin oder München"), ["Berlin oder München"])
        self.assertEqual(jobfilter.ad_locations("Office locations: Paris, Berlin"), ["Paris, Berlin"])
        self.assertEqual(jobfilter.ad_locations("* Job Location: Hamburg"), ["Hamburg"])

    def test_prose_is_not_a_location_line(self):
        self.assertEqual(jobfilter.ad_locations("We have offices in Berlin and Tampere."), [])
        self.assertEqual(jobfilter.ad_locations("Our location: the heart of Paris, near Berlin's sister city"
                                                + " x" * 80), [])


class PlaceOk(unittest.TestCase):
    def test_orbitex_berlin_in_ad_is_in(self):
        self.assertTrue(jobfilter.place_ok(job(ORBITEX), PROFILE))

    def test_other_city_only_stays_out(self):
        self.assertFalse(jobfilter.place_ok(job(" - Location: Tampere, Finland\n"), PROFILE))

    def test_berlin_in_prose_stays_out(self):
        self.assertFalse(jobfilter.place_ok(job("Our teams sit in Tampere; some colleagues travel to Berlin."), PROFILE))


if __name__ == "__main__":
    unittest.main()
