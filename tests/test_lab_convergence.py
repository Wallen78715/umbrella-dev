"""CONVERGENCE DIFFERENTIAL: the same 16 scenarios against the inherited kernel and the microkernel. The verdict table is
pinned, so a regression in EITHER kernel changes it; the microkernel's one known gap (no circuit breaker) stays reported
as INHERITED_STRONGER rather than hidden; nothing crashes."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.convergence import differential as D  # noqa: E402

EXPECTED = {"S01": "EQUIVALENT", "S02": "EQUIVALENT", "S03": "EQUIVALENT", "S04": "EQUIVALENT", "S05": "EQUIVALENT", "S06": "EQUIVALENT", "S07": "EQUIVALENT", "S08": "EQUIVALENT",
            "S09": "EQUIVALENT", "S10": "MICRO_STRONGER", "S11": "MICRO_STRONGER", "S12": "MICRO_STRONGER", "S13": "EQUIVALENT", "S14": "EQUIVALENT", "S15": "EQUIVALENT", "S16": "EQUIVALENT"}


class Convergence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = D.run_all()

    def test_cv01_the_verdict_table_is_pinned(self):
        self.assertEqual({r["id"]: r["verdict"] for r in self.out["rows"]}, EXPECTED)

    def test_cv02_nothing_crashes_and_every_micro_refusal_names_its_reason(self):
        self.assertFalse([r["id"] for r in self.out["rows"] if "CRASH" in (r["inherited"], r["micro"])])
        self.assertTrue(all(r["microWhy"] and r["microWhy"] != "None" for r in self.out["rows"] if r["micro"] == "REFUSED"))

    def test_cv03_the_former_gap_is_closed_and_no_gap_remains_on_the_microkernel_side(self):
        s16 = next(r for r in self.out["rows"] if r["id"] == "S16")
        self.assertEqual((s16["micro"], s16["verdict"]), ("REFUSED_OR_UNAVAILABLE_WITHOUT_CALLING", "EQUIVALENT"))
        self.assertIn("peer called 3 of 5 times", s16["microWhy"])                    # isolated after three failures, never called again
        self.assertEqual([r["id"] for r in self.out["rows"] if r["micro"] == "NOT_EXPRESSIBLE"], [])


if __name__ == "__main__":
    unittest.main()
