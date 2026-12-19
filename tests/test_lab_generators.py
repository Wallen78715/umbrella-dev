"""UMBRELLA 2 LAB -- GENERATORS. Every attack derived from the proof-carrying contract is refused with a named reason
(an acceptance or a crash is a finding); the automatic mutant generator credits a kill only with a control and reports
survivors as findings rather than hiding them."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from umbrella.lab.generators import attacks as GA, mutants as GM  # noqa: E402
from umbrella.lab.microkernel.calculus import Authority, Grant  # noqa: E402

T0 = 1_000_000.0


class Generators(unittest.TestCase):
    def test_g01_every_generated_attack_is_refused_with_a_reason(self):
        k = Ed25519PrivateKey.generate(); pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        auth = Authority(); g = auth.issue(Grant("A", "ask", "status", ["audit"], until=T0 + 100))
        req = {"requestId": "R1", "sender": "A", "capability": "status", "capabilityVersion": "1.2", "purpose": "audit", "policyVersion": "P7", "authorityProof": g.id,
               "provenance": {"origin": "test"}, "issuedAt": T0, "expiresAt": T0 + 60, "evidenceDependencies": ["sha256:abc"], "action": "ask"}
        c = GA.campaign(req, k, {"A": pub}, auth, "P7", {"status": "1.2"}, {"sha256:abc": b"x"}, {}, T0)
        self.assertGreaterEqual(c["attacks"], 30)
        self.assertEqual((c["accepted"], c["crashes"], c["findings"]), ([], [], []))
        self.assertTrue(all(r["reasons"] for r in c["rows"] if r["refused"]))
        self.assertTrue(all(r["refused"] for r in c["rows"] if r["attack"] != "replayBaseline"))

    def test_g02_the_mutant_generator_credits_kills_only_with_a_control_and_reports_survivors(self):
        r = GM.run(ROOT, "umbrella/lab/vocabulary.py")
        self.assertEqual(r["mutants"], 0)                                                         # a module without guards yields no mutants, honestly
        r = GM.run(ROOT, "umbrella/lab/microkernel/calculus.py", limit=2, tests=["tests.test_lab_microkernel"])
        self.assertEqual(r["mutants"], 4)                                                         # 2 guards x 2 mutations
        self.assertTrue(all(v["verdict"] in ("KILLED", "SURVIVED") for v in r["results"]))       # controls were green
        self.assertEqual(len(r["findings"]), len(r["survivors"]))
        self.assertGreaterEqual(r["killed"], 1)


if __name__ == "__main__":
    unittest.main()
