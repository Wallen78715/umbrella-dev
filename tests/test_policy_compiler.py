"""TRACK 2 §093: the constitution compiles to exact grants; a policy beyond a role's ceiling is rejected whole."""
import copy
import json
import os
import unittest

import harness  # noqa: F401
from umbrella.core import policy_compiler as PC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def policy():
    with open(os.path.join(ROOT, "docs", "track2", "POLICY.json")) as f:
        return json.load(f)


class PolicyCompiler(unittest.TestCase):
    def refused(self, p, code):
        try:
            PC.compile_policy(p)
        except PC.PolicyRejected as e:
            self.assertIn(code, str(e))
            return
        except Exception as e:                                                   # noqa: BLE001
            self.fail("crashed instead of rejecting: %r" % e)
        self.fail("ACCEPTED a policy that must be rejected (%s)" % code)

    def test_pc01_the_constitution_compiles_exactly_and_deterministically(self):
        c = PC.compile_policy(policy())
        self.assertEqual(len(c["grants"]), 7)
        self.assertEqual(c["digest"], PC.compile_policy(policy())["digest"])
        from umbrella.core import authority as A
        a = A.Authority(c["grants"])
        self.assertEqual(a.decide("MIND", "advise", "FOUNDER", "mind.ask", "review")[0], "ALLOW")
        self.assertEqual(a.decide("MIND", "execute", "FOUNDER", "mind.ask", "review")[0], "DENY")    # advice != execution

    def test_pc02_a_policy_beyond_a_ceiling_is_rejected_whole(self):
        for mutate, code in ((lambda p: p["rules"].append({"system": "MIND", "action": "execute", "target": "PRODUCT_X",
                                                           "capability": "product.update", "purpose": "review"}), "EXCEEDS_CEILING"),
                             (lambda p: p["rules"].append({"system": "WHITEBOXX", "action": "authorize", "target": "CLAIM",
                                                           "capability": "verify.claim", "purpose": "review"}), "EXCEEDS_CEILING"),
                             (lambda p: p["rules"].append({"system": "PRODUCT_X", "action": "mutate", "target": "MIND",
                                                           "capability": "product.update", "purpose": "operations"}), "FOREIGN_MUTATION"),
                             (lambda p: p["rules"].append({"system": "MIND", "action": "advise", "target": "*",
                                                           "capability": "mind.ask", "purpose": "review"}), "NOT_EXACT"),
                             (lambda p: p["rules"].append({"system": "GHOST", "action": "advise", "target": "FOUNDER",
                                                           "capability": "x", "purpose": "review"}), "UNKNOWN_ROLE")):
            p = copy.deepcopy(policy())
            mutate(p)
            with self.subTest(code):
                self.refused(p, code)

    def test_pc03_irreversible_steps_need_a_human(self):
        c = PC.compile_policy(policy())
        defn = {"id": "P1", "purpose": "operations", "steps": [{"id": "pay", "consequential": True}, {"id": "look"}]}
        self.assertEqual(PC.mission_problems(defn, c), ["NEEDS_HUMAN_APPROVAL: consequential step pay"])
        defn["steps"][0]["approval"] = True
        self.assertEqual(PC.mission_problems(defn, c), [])


if __name__ == "__main__":
    unittest.main()
