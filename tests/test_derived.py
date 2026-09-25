"""DERIVED-DOCUMENT DRIFT (R-03-006): no drift today; a hand edit, a source change without regeneration and a broken
generator are each caught and named."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import harness  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import verify_derived as V  # noqa: E402


class Derived(unittest.TestCase):
    def copy(self):
        d = tempfile.mkdtemp(prefix="derived-test-")
        self.addCleanup(shutil.rmtree, d, True)
        c = os.path.join(d, "r")
        shutil.copytree(ROOT, c, ignore=shutil.ignore_patterns(".git", "__pycache__", "quarantine"))
        return c

    def test_dd01_every_derived_document_matches_its_sources(self):
        self.assertEqual(V.verify(ROOT)["problems"], [])

    def test_dd02_a_hand_edit_and_a_stale_view_are_both_caught(self):
        c = self.copy()
        with open(os.path.join(c, "docs", "portfolio", "PORTFOLIO-RECOVERY-MAP.md"), "a") as f:
            f.write("| LION_BEAT | YES | KNOWN | RECOVERABLE | x | READY | none |\n")        # a hand edit
        self.assertIn("DRIFT: docs/portfolio/PORTFOLIO-RECOVERY-MAP.md differs from its sources", V.verify(c)["problems"])
        c2 = self.copy()
        p = os.path.join(c2, "docs", "portfolio", "registry", "HEALTHKIDZ.json")
        with open(p) as f:
            m = json.load(f)
        m["blockers"] = []                                     # the source changes; nobody regenerates the views
        with open(p, "w") as f:
            json.dump(m, f, indent=1, sort_keys=True)
        problems = V.verify(c2)["problems"]
        self.assertTrue(any(x.startswith("DRIFT: docs/portfolio/WORK-QUEUE.json") for x in problems), problems)

    def test_dd03_a_broken_generator_is_a_failure_not_a_pass(self):
        c = self.copy()
        g = os.path.join(c, "scripts", "portfolio_experiments.py")
        with open(g) as f:
            src = f.read()
        with open(g, "w") as f:
            f.write("raise SystemExit(7)\n" + src)            # fails before it can write anything
        self.assertTrue(any(x.startswith("GENERATOR_FAILED: scripts/portfolio_experiments.py") for x in V.verify(c)["problems"]))


if __name__ == "__main__":
    unittest.main()
