import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from yojobs import matching
from yojobs.mailer import match_line, render
from yojobs.models import Job

ROOT_CFG = {"matching": {"enabled": True, "criteria": ["role", "wishes"]}}
ANSWER = {"role": "strong", "wishes": "neutral", "strengths": ["Kubernetes leadership"], "gaps_list": ["Go"],
          "summary": "You fit well."}


def job(title="Head of Platform", description="We run Kubernetes.", url=None):
    return Job(source="x", title=title, company="C", url=url or f"https://x/{title}", location="Berlin",
               description=description)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = sqlite3.connect(":memory:")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def cv(self, text="# Me\nPlatform lead, Kubernetes.", wishes=None):
        (self.root / "cv").mkdir(exist_ok=True)
        (self.root / "cv" / "cv.md").write_text(text)
        if wishes:
            (self.root / "cv" / "wishes.md").write_text(wishes)


class Scoring(Base):
    def run_scoring(self, jobs, models=("gpt-oss:20b",), answer=ANSWER):
        calls = []

        def fake_post(url, body, timeout):
            calls.append(body)
            return {"message": {"content": json.dumps(answer)}}
        with mock.patch.object(matching, "ollama_models", return_value=list(models) if models is not None else None), \
                mock.patch.object(matching, "_post", fake_post), mock.patch.object(matching, "note") as note:
            matching.score_jobs(jobs, ROOT_CFG, self.root, self.db)
        return calls, note

    def test_off_by_default(self):
        j = job()
        matching.score_jobs([j], {}, self.root, self.db)
        self.assertIsNone(j.match)

    def test_scores_and_caches(self):
        self.cv(wishes="Leadership roles only")
        j = job()
        calls, _ = self.run_scoring([j])
        self.assertEqual(j.match["score"], 88)
        self.assertEqual(j.match["ratings"], {"role": "strong", "wishes": "neutral"})
        self.assertEqual(j.match["gaps"], ["Go"])
        self.assertIn("Leadership roles only", calls[0]["messages"][0]["content"])
        self.assertEqual(sorted(calls[0]["format"]["properties"]),
                         ["gaps_list", "role", "strengths", "summary", "wishes"])
        again = job()
        calls, _ = self.run_scoring([again])
        self.assertEqual((len(calls), again.match["score"]), (0, 88))   # cached: no second call

    def test_cv_change_rescores(self):
        self.cv()
        self.run_scoring([job()])
        self.cv(text="# Me\nNow a different CV.")
        calls, _ = self.run_scoring([job()])
        self.assertEqual(len(calls), 1)

    def test_no_ad_text_no_score(self):
        self.cv()
        j = job(description="")
        calls, _ = self.run_scoring([j])
        self.assertEqual((len(calls), j.match), (0, None))

    def test_problems_only_mean_no_scores(self):
        j = job()
        calls, note = self.run_scoring([j])                      # no CV
        self.assertIsNone(j.match)
        self.assertIn("no CV", note.call_args[0][0])
        self.cv()
        calls, note = self.run_scoring([j], models=None)         # Ollama not running
        self.assertIsNone(j.match)
        self.assertIn("isn't running", note.call_args[0][0])
        calls, note = self.run_scoring([j], models=["llama3:8b"])  # model missing
        self.assertIn("isn't installed", note.call_args[0][0])

    def test_criteria_are_configurable(self):
        self.cv()
        j = job()
        calls = []
        answer = {"skills": "strong", "seniority": "good", "gaps": "minor", "wishes": "matches",
                  "strengths": [], "gaps_list": [], "summary": "ok"}
        cfg = {"matching": {"enabled": True, "criteria": ["skills", "seniority", "gaps", "wishes"]}}
        with mock.patch.object(matching, "ollama_models", return_value=["gpt-oss:20b"]), \
                mock.patch.object(matching, "_post", lambda u, b, t: calls.append(b) or
                                  {"message": {"content": json.dumps(answer)}}), mock.patch.object(matching, "note"):
            matching.score_jobs([j], cfg, self.root, self.db)
        self.assertEqual(j.match["score"], 83)
        self.assertIn("seniority:", calls[0]["messages"][0]["content"])
        self.assertEqual(calls[0]["keep_alive"], 0)   # default: computed from scratch, consistent scores

    def test_keep_alive_setting(self):
        self.cv()
        calls = []
        answer = {"role": "good", "skills": "good", "strengths": [], "gaps_list": [], "summary": "ok"}
        cfg = {"matching": {"enabled": True, "keep_alive": "5m"}}
        with mock.patch.object(matching, "ollama_models", return_value=["gpt-oss:20b"]), \
                mock.patch.object(matching, "_post", lambda u, b, t: calls.append(b) or
                                  {"message": {"content": json.dumps(answer)}}), mock.patch.object(matching, "note"):
            matching.score_jobs([job()], cfg, self.root, self.db)
        self.assertEqual(calls[0]["keep_alive"], "5m")

    def test_invalid_criteria_fall_back_to_default(self):
        with mock.patch.object(matching, "note") as note:
            self.assertEqual(matching.criteria({"criteria": ["role", "salary"]}), ["role", "skills"])
            self.assertEqual(matching.criteria({"criteria": ["role", "role", "skills"]}), ["role", "skills"])
        self.assertEqual(matching.criteria({"criteria": ["role", "skills", "seniority", "gaps", "wishes"]}),
                         ["role", "skills", "seniority", "gaps", "wishes"])  # all five is allowed
        self.assertTrue(note.called)
        self.assertEqual(matching.criteria({"criteria": ["role"]}), ["role"])

    def test_score_from_ratings(self):
        self.assertEqual(matching.compute_score({"role": "strong", "wishes": "matches"}), 100)
        self.assertEqual(matching.compute_score({"role": "good", "wishes": "matches"}), 75)
        self.assertLess(matching.compute_score({"role": "strong", "wishes": "conflicts"}), 35)


    def test_asks_for_enough_context(self):
        self.cv()
        calls, _ = self.run_scoring([job()])
        self.assertEqual(calls[0]["options"]["num_ctx"], 16384)

    def test_empty_answer_is_reported_not_crashing(self):
        self.cv()
        j = job()
        with mock.patch.object(matching, "ollama_models", return_value=["gpt-oss:20b"]), \
                mock.patch.object(matching, "_post", lambda *a: {"message": {"content": ""}, "done_reason": "length"}), \
                mock.patch.object(matching, "note") as note:
            matching.score_jobs([j], ROOT_CFG, self.root, self.db)
        self.assertIsNone(j.match)
        self.assertIn("no answer", note.call_args[0][0])
        self.assertIn("context_tokens", note.call_args[0][0])

class Output(unittest.TestCase):
    def test_sorting_and_lines(self):
        a, b, c = job("A"), job("B"), job("C")
        a.match = {"score": 60, "ratings": {"role": "partial"}, "strengths": [], "gaps": [], "summary": ""}
        b.match = {"score": 90, "ratings": {"role": "strong", "wishes": "matches"}, "strengths": ["Kubernetes leadership"],
                   "gaps": ["Go"], "summary": "You fit well."}
        self.assertEqual([j.title for j in matching.by_score([a, c, b])], ["B", "A", "C"])
        self.assertEqual(match_line(b.match),
                         "CV match 90% · role: strong · wishes: matches · strong: Kubernetes leadership · gaps: Go")
        text, html = render([b, c], [])
        self.assertIn("CV match 90%", text)
        self.assertIn("You fit well.", text)
        self.assertIn("CV match 90%", html)


class CvFiles(Base):
    def test_first_supported_file_wins(self):
        (self.root / "cv").mkdir()
        (self.root / "cv" / "cv.txt").write_text("text cv")
        (self.root / "cv" / "cv.md").write_text("markdown cv")
        f, text, wishes = matching.load_cv(self.root, matching.settings(ROOT_CFG))
        self.assertEqual((f.name, text, wishes), ("cv.md", "markdown cv", ""))


    def test_any_file_name(self):
        import os
        (self.root / "cv").mkdir()
        (self.root / "cv" / "wishes.md").write_text("wishes")
        (self.root / "cv" / ".DS_Store").write_text("junk")
        old, new = self.root / "cv" / "Old_CV.txt", self.root / "cv" / "CV_Name_2026.txt"
        old.write_text("old"); new.write_text("new")
        os.utime(old, (1, 1))
        f, text, wishes = matching.load_cv(self.root, matching.settings(ROOT_CFG))
        self.assertEqual((f.name, text, wishes), ("CV_Name_2026.txt", "new", "wishes"))

    def test_personal_info_is_not_the_cv(self):
        import os
        (self.root / "cv").mkdir()
        cv = self.root / "cv" / "CV_Name_2026.txt"
        cv.write_text("the cv")
        os.utime(cv, (1, 1))  # older than personal_info.md
        (self.root / "cv" / "personal_info.md").write_text("- Phone: ...")
        f, text, _ = matching.load_cv(self.root, matching.settings(ROOT_CFG))
        self.assertEqual((f.name, text), ("CV_Name_2026.txt", "the cv"))

    def test_cv_file_setting(self):
        (self.root / "cv").mkdir()
        (self.root / "cv" / "cv.md").write_text("generic cv")
        (self.root / "cv" / "Mine.txt").write_text("named cv")
        s = {**matching.settings(ROOT_CFG), "cv_file": "Mine.txt"}
        f, text, _ = matching.load_cv(self.root, s)
        self.assertEqual((f.name, text), ("Mine.txt", "named cv"))
        s["cv_file"] = "Missing.pdf"  # a named file that isn't there: no CV, not another file
        self.assertEqual(matching.load_cv(self.root, s)[0], None)

class NearMissOutcome(unittest.TestCase):
    def test_lines(self):
        j = job("Lead .Net Engineer – Autobahn Platform")
        j.company = "Deutsche Bank"
        j.match = {"score": 4}
        self.assertEqual(matching.near_miss_outcome(j, "no Kubernetes in the ad", 75),
                         "  near miss Deutsche Bank — Lead .Net Engineer – Autobahn Platform (no Kubernetes in the ad):"
                         " CV match 4% < 75% → not emailed, kept for the weekly summary")
        j.match = {"score": 80}
        self.assertIn("CV match 80% ≥ 75% → emailed with the matches", matching.near_miss_outcome(j, "x", 75))
        j.match = None
        self.assertIn("no CV match → not emailed", matching.near_miss_outcome(j, "x", 75))


class StrongNearMisses(Base):
    """Near misses with a high CV match are emailed right away (strong_near_misses)."""
    def pick(self, near, cfg=ROOT_CFG, answer=ANSWER, skip=lambda j: False):
        self.cv()
        calls = []
        with mock.patch.object(matching, "ollama_models", return_value=["gpt-oss:20b"]), \
                mock.patch.object(matching, "_post", lambda u, b, t: calls.append(b) or
                                  {"message": {"content": json.dumps(answer)}}), mock.patch.object(matching, "note"):
            return matching.strong_near_misses(near, cfg, self.root, self.db, skip=skip), calls

    def test_high_score_is_picked(self):
        j = job("Infrastructure Manager", "AI Ops on GCP.")
        picked, _ = self.pick([(j, "no Kubernetes in the ad")])   # strong role, neutral wishes: 88
        self.assertEqual(picked, [(j, "no Kubernetes in the ad")])

    def test_low_score_stays_a_near_miss(self):
        picked, _ = self.pick([(job(), "no Kubernetes in the ad")], answer={**ANSWER, "role": "partial"})
        self.assertEqual(picked, [])

    def test_threshold_and_off_switch(self):
        cfg = {"matching": {**ROOT_CFG["matching"], "near_miss_min_score": 90}}
        self.assertEqual(self.pick([(job(), "no Kubernetes in the ad")], cfg)[0], [])
        cfg = {"matching": {**ROOT_CFG["matching"], "near_miss_min_score": 0}}
        picked, calls = self.pick([(job(), "no Kubernetes in the ad")], cfg)
        self.assertEqual((picked, calls), ([], []))                 # off: nothing scored
        self.assertEqual(matching.strong_near_misses([(job(), "x")], {}, self.root, self.db), [])  # matching off

    def test_skips_known_and_textless_and_limits_per_run(self):
        near = [(job(f"Platform Manager {i}"), "no Kubernetes in the ad") for i in range(8)]
        near.insert(0, (job("No Text", ""), "ad text not available"))
        known = near[1][0]
        picked, calls = self.pick(near, skip=lambda j: j is known)
        self.assertEqual(len(calls), 5)                              # near_misses_per_run
        self.assertNotIn(known, [j for j, _ in picked])
        self.assertNotIn("No Text", [j.title for j, _ in picked])

    def test_cached_scores_are_not_asked_again(self):
        near = [(job(), "no Kubernetes in the ad")]
        self.pick(near)
        _, calls = self.pick([(job(), "no Kubernetes in the ad")])
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
