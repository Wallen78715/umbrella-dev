"""UMBRELLA 2 LAB -- SYNTHETIC FEDERATION. A seeded universe is reproducible; discovery grants nothing; unavailable
peers are refused at compile time; a degraded read-only mission over adversarial peers ends PARTIALLY_SUCCEEDED with
every failure named; the scale record carries its environment."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.missions import compiler as MC  # noqa: E402
from umbrella.lab.policy.compiler import compile_policy  # noqa: E402
from umbrella.lab.synthetic import universe as U  # noqa: E402

T0 = 1_000_000.0
POLICY = {"version": "P-ALL", "rules": [{"id": "reads", "principal": "AUDITOR", "may": ["read"], "mayNot": ["write"], "resources": [], "purposes": ["audit"]}]}


class Synthetic(unittest.TestCase):
    def test_s01_a_seeded_universe_is_reproducible_and_discovery_grants_nothing(self):
        a, b = U.generate(50, seed=3), U.generate(50, seed=3)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertNotEqual(json.dumps(U.generate(50, seed=4), sort_keys=True), json.dumps(a, sort_keys=True))
        k = U.kernel_for(a); before = set(k.authority.grants)
        found = U.discover(a, ".status")
        self.assertEqual((len(found), set(k.authority.grants)), (50, before))

    def test_s02_unavailable_peers_are_refused_at_compile_time_and_adversaries_end_truthfully(self):
        uni = U.generate(60, seed=11); g = compile_policy(POLICY); k = U.kernel_for(uni)
        needs = list(uni["registry"])
        graph = MC.compile_mission({"purpose": "audit", "type": "READ_ONLY", "requester": "AUDITOR", "needs": needs, "degraded": True}, uni["registry"], g, T0)
        unavailable = [c for c in needs if not uni["registry"][c]["available"]]
        self.assertEqual(sorted(f["step"] for f in graph["findings"] if f["code"] == "UNAVAILABLE_PEER"), sorted(unavailable))
        self.assertEqual(graph["executable"], not unavailable)
        ok = [c for c in needs if uni["registry"][c]["available"]]
        graph = MC.compile_mission({"purpose": "audit", "type": "READ_ONLY", "requester": "AUDITOR", "needs": ok, "degraded": True, "maxAge": 60}, uni["registry"], g, T0)
        out = MC.execute(graph, k, g, T0)
        profiles = {uni["registry"][c]["peer"]: uni["peers"][uni["registry"][c]["peer"]]["profile"] for c in ok}
        bad = [p for p, prof in profiles.items() if prof not in ("HONEST", "CONFIDENCE")]        # a CONFIDENCE peer answers; its certainty is capped to an assertion
        self.assertEqual(out["state"], "PARTIALLY_SUCCEEDED" if bad else "SUCCEEDED")
        by_state = {}
        for r in out["results"]:
            by_state[r["state"]] = by_state.get(r["state"], 0) + 1
        self.assertEqual(by_state.get("RESULT", 0), len(ok) - len(bad))                              # every honest peer answered, every adversary is named
        self.assertTrue(all(r["why"] for r in out["results"] if r["state"] != "RESULT"))

    def test_s03_the_scale_record_names_its_environment_and_claims_nothing_beyond_it(self):
        p = os.path.join(ROOT, "evidence", "lab-scale.json")
        if not os.path.exists(p):
            self.skipTest("EXTERNAL_ARTIFACT_MISSING: evidence/lab-scale.json (run scripts/lab_scale.py)")
        with open(p) as f:
            d = json.load(f)
        self.assertTrue({"os", "python", "machine"} <= set(d["environment"]))
        self.assertEqual([r["peers"] for r in d["runs"]], [10, 100, 1000])
        self.assertNotIn("internet", json.dumps(d).lower())


if __name__ == "__main__":
    unittest.main()
