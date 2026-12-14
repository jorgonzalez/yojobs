import unittest

from yojobs.rolelevel import IC, SECOND_LINE, flags

# trimmed from ads the user reviewed (Dec 2026)
SCOUT24 = ("As Technical Lead, you will set the platform's technical direction and continue to build and operate "
           "software. This is an individual-contributor role in a department of 12 engineers. You will report to "
           "the Head of Application Platform and work with senior engineers, product teams, Product Managers, "
           "Engineering Managers and Security.")
RIVERTY = ("In this role, you lead our Tech Operations area. Through the Team Leads of ITSM, 2nd Level IT Support "
           "and our central Observability Platform, you build the operational foundation. Proven experience "
           "leading leaders in IT operations, SRE or platform environments.")
JUSTMARKETS = "3+ years in an engineering management role, including managing Engineering Managers"
MISTRAL = ("Your reports are Engineering Managers and Team Leads. Manage and grow your managers. You have led "
           "engineering organisations as a manager of managers, running several teams through their leads at once.")
SYNTHESIA = "Proven experience leading Engineering Managers and multiple engineering teams"
ASHBY_EM = ("For junior EMs we try to stay within 6 direct reports. You love being technical and can hold in-depth "
            "conversations with direct reports from infra to backend to frontend.")
ICEYE_EM = ("Lead, hire, and develop the Platform Engineering team including performance management. "
            "You do not need to be the team's strongest engineer.")


class Flags(unittest.TestCase):
    def test_ic(self):
        for text in [SCOUT24,
                     "This is a hands-on individual-contributor role combining strong software engineering.",
                     "A hands-on technical leadership role with no people management responsibilities.",
                     "The role is an IC position on our platform team.",
                     "You will work as an individual contributor alongside the platform team.",
                     "This is not a people management role."]:
            self.assertEqual(flags(text), [IC], text)

    def test_second_line(self):
        for text in [RIVERTY, JUSTMARKETS, MISTRAL, SYNTHESIA,
                     "Experience managing managers and function heads."]:
            self.assertEqual(flags(text), [SECOND_LINE], text)

    def test_first_line_or_no_statement(self):
        for text in [ASHBY_EM, ICEYE_EM,
                     "Work closely with Engineering Managers and Product Managers.",
                     "Work closely with Founders and Team Leads to improve hiring workflows.",
                     "You grew from an individual contributor into management.",
                     "Mentor individual contributors and help them grow.",
                     "At least 3 years of direct people management of software engineers.",
                     ""]:
            self.assertEqual(flags(text), [], text)


if __name__ == "__main__":
    unittest.main()
