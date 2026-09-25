"""TRACK 2 PHASE 4: ORCHESTRA assembles and never authors -- no fourth brain."""
import unittest

import harness  # noqa: F401
from umbrella.core import orchestra as O


def c(system, role, state, claim="package integrity", result=None, provenance=None):
    return {"system": system, "role": role, "state": state, "claim": claim, "result": result,
            "provenance": provenance or ["%s answer" % system]}


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


class Orchestra(unittest.TestCase):
    def test_or01_unknown_plus_insufficient_is_unable_to_establish_never_safe(self):
        p = O.combine([c("MIND", "REASONER", "UNKNOWN"), c("WHITEBOXX", "VERIFIER", "INSUFFICIENT_EVIDENCE")])
        self.assertEqual(p["conclusion"], "UNABLE_TO_ESTABLISH")                          # §011
        self.assertEqual([a["state"] for a in p["abstentions"]], ["UNKNOWN", "INSUFFICIENT_EVIDENCE"])   # §021

    def test_or02_quorum_is_not_truth(self):
        p = O.combine([c("A", "REASONER", "RESULT", result="yes"), c("B", "REASONER", "RESULT", result="yes"),
                       c("C", "REASONER", "RESULT", result="yes"), c("D", "VERIFIER", "NO_EVIDENCE")])
        self.assertEqual(p["conclusion"], "CONTRIBUTIONS_ONLY")                           # §022: 3 of 4 is not truth
        self.assertEqual(p["agreement"]["package integrity"]["distinctAnswers"], 1)
        self.assertEqual(p["abstentions"][0]["system"], "D")                              # the abstention survives

    def test_or03_conflict_is_surfaced_not_resolved(self):
        p = O.combine([c("MIND", "REASONER", "RESULT", result="consistent"), c("WHITEBOXX", "VERIFIER", "RESULT", result="hash mismatch")])
        self.assertEqual(p["conclusion"], "CONFLICT")
        self.assertEqual(sorted(x["system"] for x in p["conflicts"][0]["positions"]), ["MIND", "WHITEBOXX"])
        self.assertEqual(p["conflicts"][0]["nextAction"], "HUMAN_RESOLUTION")

    def test_or04_degrade_do_not_lie(self):
        p = O.combine([c("MIND", "REASONER", "RESULT", result="looks fine"), c("WHITEBOXX", "VERIFIER", "UNAVAILABLE")])
        self.assertIn("VERIFICATION_UNAVAILABLE", p["degraded"])                         # §072
        self.assertEqual(p["conclusion"], "CONTRIBUTIONS_ONLY")
        p = O.combine([c("PRODUCT_X", "PRODUCT", "TIMEOUT_OUTCOME_UNKNOWN")])
        self.assertEqual((p["degraded"], p["conclusion"]), (["DOMAIN_STATE_UNAVAILABLE"], "UNABLE_TO_ESTABLISH"))

    def test_or05_no_invisible_fourth_brain(self):
        ins = [c("MIND", "REASONER", "RESULT", result="scenario analysis", provenance=["MIND 47f41a4"]),
               c("WHITEBOXX", "VERIFIER", "RESULT", claim="artifact hash", result="verified", provenance=["WBX 469293d"]),
               c("CAPTAIN", "COMMUNICATOR", "REFUSED")]
        p = O.combine(ins)
        allowed = set(O.VOCABULARY) | set(O.ABSTAIN) | set(strings(ins)) | {
            "RESULT", "FACT_CONFLICT", "HUMAN_RESOLUTION", "agreement is metadata, not evidence",
            "nobody: ORCHESTRA assembles, it does not conclude"}
        authored = [s for s in strings(p) if s not in allowed]
        self.assertEqual(authored, [])                                                 # §089: nothing invented
        self.assertEqual([(x["system"], x["result"]) for x in p["contributions"]],       # §088: who said what
                         [("MIND", "scenario analysis"), ("WHITEBOXX", "verified")])


if __name__ == "__main__":
    unittest.main()
