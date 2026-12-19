"""UMBRELLA 2 LAB -- COMPOSITION AND INVENTION. Types matching is not enough: authority, privacy, epistemics, versions
and failure states each refuse; a composed chain's truth is its weakest link and every link keeps its own status; the
invention engine proposes only compositions that pass, at X0, and registers nothing."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.composition import engine as C  # noqa: E402

STATE = {"name": "product.state", "inputs": {"productId": "str"}, "outputs": {"state": "dict", "artifactHash": "str"}, "action": "read", "ceiling": "read", "acceptsData": "PUBLIC", "producesData": "PERSONAL",
         "requiresTruth": "HYPOTHESIS", "producesTruth": "OBSERVATION", "versions": ["1"], "failureStates": ["UNAVAILABLE"]}
REASON = {"name": "mind.reason", "inputs": {"state": "dict"}, "outputs": {"explanation": "str", "artifactHash": "str"}, "action": "advise", "ceiling": "advise", "acceptsData": "PERSONAL", "producesData": "PERSONAL",
          "requiresTruth": "HYPOTHESIS", "producesTruth": "INFERENCE", "versions": ["1"], "failureStates": ["NO_ANSWER"]}
VERIFY = {"name": "whiteboxx.verify", "inputs": {"artifactHash": "str"}, "outputs": {"explanation": "str", "verdict": "str"}, "action": "verify", "ceiling": "verify", "acceptsData": "PERSONAL", "producesData": "PERSONAL",
          "requiresTruth": "HYPOTHESIS", "producesTruth": "VERIFICATION", "versions": ["1"], "failureStates": ["NO_VERIFICATION_AVAILABLE"]}
EXPLAIN = {"name": "captain.explain", "inputs": {"explanation": "str", "verdict": "str"}, "outputs": {"text": "str"}, "action": "answer", "ceiling": "answer", "acceptsData": "PERSONAL", "producesData": "PERSONAL",
           "requiresTruth": "HYPOTHESIS", "producesTruth": "ASSERTION", "versions": ["1"], "failureStates": ["CANNOT_EXPLAIN"]}


class Composition(unittest.TestCase):
    def test_c01_a_trusted_explanation_keeps_reasoning_and_verification_apart(self):
        c = C.chain(STATE, REASON, VERIFY, EXPLAIN, name="TRUSTED_EXPLANATION")
        self.assertEqual(c["state"], "COMPOSED")
        self.assertEqual(c["producesTruth"], "INFERENCE")                                           # the weakest link, never 'verified'
        self.assertEqual(c["truthProvenance"], {"product.state": "OBSERVATION", "mind.reason": "INFERENCE", "whiteboxx.verify": "VERIFICATION", "captain.explain": "ASSERTION"})
        self.assertEqual(C.ACTION_RANK[c["ceiling"]], max(C.ACTION_RANK[x["action"]] for x in (STATE, REASON, VERIFY, EXPLAIN)))   # exactly the links' need, no more
        self.assertTrue(any(w.startswith("AUTHORITY") for w in C.chain(STATE, REASON, VERIFY, EXPLAIN, limit="read")["why"]))     # beyond a declared limit: refused
        self.assertEqual(sorted(c["failureStates"]), ["CANNOT_EXPLAIN", "NO_ANSWER", "NO_VERIFICATION_AVAILABLE", "UNAVAILABLE"])

    def test_c02_types_matching_is_not_enough(self):
        cases = [("schema", dict(REASON, inputs={"state": "list"}), "SCHEMA"),
                 ("authority", dict(REASON, action="write"), "AUTHORITY"),
                 ("privacy", dict(REASON, acceptsData="PUBLIC"), "PRIVACY"),
                 ("epistemics", dict(REASON, requiresTruth="VERIFICATION"), "EPISTEMICS"),
                 ("version", dict(REASON, versions=["2"]), "VERSION"),
                 ("failure states", dict(REASON, failureStates=[]), "FAILURE")]
        for name, b, code in cases:
            with self.subTest(name):
                r = C.compose(STATE, b, limit="advise")
                self.assertEqual(r["state"], "REFUSED")
                self.assertTrue(any(w.startswith(code) for w in r["why"]), r["why"])
        sim = dict(STATE, producesTruth="SIMULATION")
        self.assertEqual(C.compose(sim, REASON)["state"], "REFUSED")                                # a simulation cannot feed a real consumer

    def test_c03_the_invention_engine_proposes_only_passing_compositions_at_x0_and_registers_nothing(self):
        reg = {c["name"]: c for c in (STATE, REASON, VERIFY, EXPLAIN)}
        before = copy.deepcopy(reg)
        props = C.propose(reg, existing={"product.state>mind.reason"})
        self.assertTrue(props)
        self.assertTrue(all(p["stage"] == "X0" and p["registered"] is False and p["likelyValue"].startswith("UNKNOWN") for p in props))
        self.assertNotIn("product.state>mind.reason", [p["proposal"] for p in props])                # already known: not proposed again
        self.assertTrue(all(C.compose(reg[p["participants"][0]], reg[p["participants"][1]])["state"] == "COMPOSED" for p in props))
        self.assertEqual(reg, before)


if __name__ == "__main__":
    unittest.main()
