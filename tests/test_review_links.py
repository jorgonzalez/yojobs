import unittest
from datetime import datetime, timezone

from yojobs import mailer
from yojobs.models import Job


def job(company):
    return Job(source="companies", title="SRE Team Lead", company=company, url="https://x/job/1",
               location="Berlin", description="", published=datetime(2026, 12, 8, tzinfo=timezone.utc))


class ReviewName(unittest.TestCase):
    def test_legal_forms_are_dropped(self):
        for raw, want in [("Ada Health GmbH", "Ada Health"),
                          ("Distribusion Technologies GmbH", "Distribusion Technologies"),
                          ("Foo GmbH & Co. KG", "Foo"),
                          ("Mistral AI SAS", "Mistral AI"),
                          ("Acme, Inc.", "Acme"),
                          ("paymenttools", "paymenttools"),
                          ("  1GLOBAL  ", "1GLOBAL")]:
            self.assertEqual(mailer.review_name(raw), want, raw)

    def test_a_legal_form_alone_is_kept(self):
        self.assertEqual(mailer.review_name("GmbH"), "GmbH")


class ReviewLinks(unittest.TestCase):
    def test_search_urls(self):
        links = dict(mailer.review_links("Ada Health GmbH"))
        self.assertEqual(links["Kununu"], "https://www.kununu.com/de/search?q=Ada+Health")
        self.assertEqual(links["Glassdoor"], "https://www.glassdoor.de/Search/results.htm?keyword=Ada+Health")

    def test_no_company_no_links(self):
        self.assertEqual(mailer.review_links(""), [])

    def test_email_has_the_links(self):
        text, body = mailer.render([job("Foo & Bar GmbH")], [])
        self.assertIn("reviews: Kununu https://www.kununu.com/de/search?q=Foo+%26+Bar", text)
        self.assertIn('href="https://www.glassdoor.de/Search/results.htm?keyword=Foo+%26+Bar"', body)
        self.assertIn(">Kununu</a>", body)

    def test_email_without_company_has_no_reviews_line(self):
        text, body = mailer.render([job("")], [])
        self.assertNotIn("reviews:", text)
        self.assertNotIn("Reviews:", body)


if __name__ == "__main__":
    unittest.main()
