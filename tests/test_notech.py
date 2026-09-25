"""FOUNDER NO-TECH MODE (Order 02 §064): declared sentences only; bounded jobs; blocked when files are absent;
decisions for gated or high-assurance work; UNKNOWN for everything else."""
import json
import os
import tempfile
import unittest

import harness  # noqa: F401
from umbrella.portfolio import notech as N, registry as R, work as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class NoTech(unittest.TestCase):
    def setUp(self):
        self.reg = R.Registry(os.path.join(ROOT, "docs", "portfolio", "registry"))
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        self.q = W.queue_at(os.path.join(d, "q.jsonl"))
        with open(os.path.join(ROOT, "docs", "portfolio", "WORK-QUEUE.json")) as f:
            self.wq = json.load(f)

    def test_nt01_fix_healthkidz_mobile_is_a_bounded_blocked_job(self):
        r = N.translate("Fix HealthKidz mobile", self.reg, self.q, job_id="JOB-N1")
        j = r["job"]
        self.assertEqual((j["project"], j["workClass"], j["status"]), ("HEALTHKIDZ", "repair", "BLOCKED"))  # files absent
        self.assertIn("health or safety claims", j["forbidden"])
        self.assertIn("business logic", j["forbidden"])
        self.assertTrue(j["requiredProof"] and j["completionCondition"] and j["allowed"])
        self.assertEqual(j["authority"], W.STANDING)

    def test_nt02_gated_or_high_assurance_requests_become_decisions(self):
        for s in ("Fix HeartAid mobile", "Publish Lion Beat"):
            with self.subTest(s):
                r = N.translate(s, self.reg, self.q, job_id="JOB-N2")
                self.assertTrue(r["refusal"].startswith("REFUSED_NEEDS_FOUNDER"))
                self.assertNotIn("job", r)

    def test_nt03_nothing_undeclared_is_guessed(self):
        for s in ("Delete everything", "make us rich", "fix it"):
            with self.subTest(s):
                r = N.translate(s, self.reg, self.q, job_id="JOB-N3")
                self.assertEqual(r["understoodAs"], "UNKNOWN")
                self.assertNotIn("job", r)
        r = N.translate("Fix Atlantis mobile", self.reg, self.q, job_id="JOB-N4")
        self.assertIn("no project called", r["refusal"])

    def test_nt04_questions_are_answered_from_the_registry(self):
        r = N.translate("What needs my decision?", self.reg, self.q, job_id="JOB-N5", work_queue=self.wq)
        self.assertEqual(r["answer"], [i["item"] for i in self.wq["founder_decision"]])


if __name__ == "__main__":
    unittest.main()
