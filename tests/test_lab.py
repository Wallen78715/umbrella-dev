"""UMB-X LAB instruments: an instrument that measures wrongly would pass defects, so it is tested like code."""
import unittest

import harness  # noqa: F401
from umbrella.lab import ui_qa as Q


class Instruments(unittest.TestCase):
    def test_l01_wcag_contrast_is_computed_correctly(self):
        self.assertAlmostEqual(Q.contrast((0, 0, 0), (255, 255, 255)), 21.0, places=2)
        self.assertAlmostEqual(Q.contrast((255, 255, 255), (255, 255, 255)), 1.0, places=6)
        self.assertAlmostEqual(Q.contrast((118, 118, 118), (255, 255, 255)), 4.54, places=2)   # the WCAG AA edge grey
        self.assertAlmostEqual(Q.contrast((255, 255, 255), (118, 118, 118)), 4.54, places=2)   # order does not matter
        self.assertEqual(Q.blend((255, 255, 255), 0.5, (0, 0, 0)), (128, 128, 128))
        self.assertEqual(Q.parse_rgb("rgba(10, 20, 30, 0.25)"), ((10, 20, 30), 0.25))


    def test_l02_reached_is_not_killed_and_unmeasured_is_not_correct(self):
        from umbrella.lab import claim_check as CC
        base = dict(project="P", candidate="c", property="p", location="f:1", appliedUniquely=True, owningCheck="t",
                    otherChecksFailed=None, crashed=False, restored=True)
        recs = [CC.record(mutantId="ran-but-survived", owningCheckFailed=False, reached=True, **base),
                CC.record(mutantId="killed-reach-unmeasured", owningCheckFailed=True, reached=None, **base)]
        v = {(x["mutantId"], x["claim"]): x["verdict"] for x in CC.validate(recs, {
            "ran-but-survived": {"reached": True, "killed": True},
            "killed-reach-unmeasured": {"reached": True, "killed": True},
            "never-recorded": {"killed": True}})}
        self.assertEqual(v[("ran-but-survived", "reached")], "CORRECT")        # the line ran ...
        self.assertEqual(v[("ran-but-survived", "killed")], "FALSE")           # ... and proves nothing about the property
        self.assertEqual(v[("killed-reach-unmeasured", "reached")], "INCOMPLETE")
        self.assertEqual(v[("never-recorded", "killed")], "INCOMPLETE")
        with self.assertRaises(ValueError):
            CC.record(mutantId="x", **{k: v2 for k, v2 in base.items() if k != "restored"}, owningCheckFailed=True, reached=True)

    def test_l03_the_same_checker_validates_two_projects_and_can_say_false(self):
        import json, os
        from umbrella.lab import claim_check as CC
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        def load(*parts):
            with open(os.path.join(root, *parts)) as f:
                return json.load(f)
        x01 = load("evidence", "experiments", "wbx-kernel-mutants.json")
        r, c = CC.from_whiteboxx_x01(x01)
        self.assertEqual(CC.summary(CC.validate(r, c)), {"reached": {"CORRECT": 343}, "killed": {"CORRECT": 343}})
        r[0]["reached"] = False                                                  # a measurement that disagrees
        self.assertEqual(CC.summary(CC.validate(r, c))["reached"], {"CORRECT": 342, "FALSE": 1})
        mut = load("evidence", "mutation-results.json")
        rea = load("evidence", "reachability-results.json")
        r2, c2 = CC.from_umbrella(mut, rea, "ee3b5f9")
        s = CC.summary(CC.validate(r2, c2))
        self.assertEqual(set(s["reached"]), {"CORRECT"})
        self.assertEqual(set(s["killed"]), {"CORRECT"})


    def test_l04_no_battery_leaks_a_file_handle(self):
        """F-U83: the builder leaked file handles in new tests four times (F-U6, F-U19, F-U61, F-U83); catch the
        pattern mechanically before the gate has to."""
        import os, re
        here = os.path.dirname(os.path.abspath(__file__))
        leaks = []
        for f in sorted(os.listdir(here)):
            if f.startswith("test_") and f.endswith(".py"):
                with open(os.path.join(here, f)) as fh:
                    for n, line in enumerate(fh, 1):
                        if re.search(r"(json\.load|\.read|\.write)\(\s*open\(|open\([^)]*\)\.(read|write)\(|\bin open\(", line):
                            leaks.append("%s:%d" % (f, n))
        self.assertEqual(leaks, [])


    def test_l05_every_mutant_id_is_unique(self):
        """An ID that means two things has no place in an audit trail (PK01-PK03 once collided)."""
        import mutation
        ids = [name.split()[0] for name, _, _, _ in mutation.MUTANTS]
        self.assertEqual(sorted(i for i in set(ids) if ids.count(i) > 1), [])


    def test_l06_refusal_assertions_fail_instead_of_crashing(self):
        """D-T2-009 recurred three times: `x[0].startswith(` on a possibly empty list and `["refusalReason"].startswith(`
        on a possibly-None field turn a mutant's acceptance into a CRASH, which earns no credit (§075). Scan for them."""
        import os, re
        here = os.path.dirname(os.path.abspath(__file__))
        risky = re.compile(r"\)\[0\]\.startswith\(|[^(]\[\"refusalReason\"\]\.startswith\(")
        found = []
        for f in sorted(os.listdir(here)):
            if f.startswith("test_") and f.endswith(".py") and f != "test_lab.py":
                with open(os.path.join(here, f)) as fh:
                    found += ["%s:%d" % (f, n) for n, line in enumerate(fh, 1) if risky.search(line)]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
