"""UMBRELLA 2 LAB -- PROOF-CARRYING FEDERATION. A request proves itself under the policy in force or is refused with
the exact missing or failing proof; a response carries its truth status and uncertainty; downstream may only weaken a
claim; SIMULATION can never be presented as anything else."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from umbrella.lab.microkernel.calculus import Authority, Grant  # noqa: E402
from umbrella.lab.proofcarrying import protocol as P  # noqa: E402

T0 = 1_000_000.0


def keypair():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class ProofCarrying(unittest.TestCase):
    def setUp(self):
        self.k, pub = keypair()
        self.trust = {"A": pub}
        self.auth = Authority()
        self.g = self.auth.issue(Grant("A", "ask", "status", ["audit"], until=T0 + 100))
        self.w = self.auth.issue(Grant("A", "mutate", "status", ["repair"], decision="FR-9", side_effects="PRODUCT_STATE"))
        self.evidence = {"sha256:abc": b"x"}
        self.decisions = {"FR-9": {"status": "CURRENT", "approves": {"action": "write", "capability": "status", "purpose": "repair"}}}
        self.req = {"requestId": "R1", "sender": "A", "capability": "status", "capabilityVersion": "1.2", "purpose": "audit", "policyVersion": "P7",
                    "authorityProof": self.g.id, "provenance": {"origin": "test"}, "issuedAt": T0, "expiresAt": T0 + 60, "evidenceDependencies": ["sha256:abc"], "action": "ask"}

    def accept(self, req, now=T0, policy="P7", sign_with=None):
        try:
            return P.accept_request(P.sign_request(req, sign_with or self.k), self.trust, self.auth, policy, {"status": "1.2"}, self.evidence, self.decisions, now)
        except Exception as e:                                                       # noqa: BLE001 -- a receiver that crashes has not refused
            self.fail("the receiver CRASHED instead of refusing: %r" % e)

    def test_p01_a_request_that_proves_itself_is_accepted(self):
        self.assertEqual(self.accept(self.req), [])

    def test_p02_every_missing_proof_is_named_and_refused(self):
        for k in P.REQ_PROOF:
            r = dict(self.req); del r[k]
            with self.subTest(k):
                self.assertTrue(any(x.startswith("INCOMPLETE_PROOF_CONTEXT") for x in self.accept(r)))   # a mutant's acceptance must FAIL, never crash

    def test_p03_identity_policy_version_freshness_evidence_and_authority_are_each_checked(self):
        other, _ = keypair()
        self.assertIn("IDENTITY_PROOF_FAILED", self.accept(self.req, sign_with=other))
        self.assertTrue(any(x.startswith("POLICY_VERSION_MISMATCH") for x in self.accept(self.req, policy="P8")))     # yesterday's policy does not authorize today
        self.assertIn("CAPABILITY_VERSION_MISMATCH", self.accept(dict(self.req, capabilityVersion="9.9")))
        self.assertIn("EVIDENCE_STALE: request expired", self.accept(self.req, now=T0 + 61))
        self.assertIn("FRESHNESS_WINDOW_INVALID", self.accept(dict(self.req, expiresAt=T0 + 10_000)))
        self.assertTrue(any(x.startswith("EVIDENCE_DEPENDENCY_UNRESOLVED") for x in self.accept(dict(self.req, evidenceDependencies=["sha256:nope"]))))
        self.assertTrue(any(x.startswith("AUTHORITY_DENIED") for x in self.accept(dict(self.req, purpose="export"))))
        self.assertTrue(any(x.startswith("AUTHORITY_PROOF_MISMATCH") for x in self.accept(dict(self.req, authorityProof="G-forged"))))

    def test_p04_a_consequential_action_needs_a_current_human_approval(self):
        m = dict(self.req, action="mutate", purpose="repair", authorityProof=self.w.id)
        self.assertTrue(any(x.startswith("HUMAN_APPROVAL_REQUIRED") for x in self.accept(m)))
        self.assertEqual(self.accept(dict(m, humanApproval="FR-9")), [])
        self.decisions["FR-9"]["status"] = "SUPERSEDED"
        out = self.accept(dict(m, humanApproval="FR-9"))
        self.assertTrue(any(x.startswith("HUMAN_APPROVAL_REQUIRED") for x in out) and any(x.startswith("AUTHORITY_DENIED") for x in out))

    def test_p05_responses_carry_their_truth_and_downstream_may_only_weaken(self):
        resp = P.make_response(self.req, "P", "INFERENCE", "likely fine", ["sha256:abc"], {"origin": "P"}, "moderate", "P7", "SUCCEEDED", now=T0)
        self.assertEqual(P.accept_response(resp, self.req), [])
        self.assertEqual(P.accept_response(dict(resp, requestId="R2"), self.req), ["CORRELATION_MISMATCH"])
        self.assertTrue(any(x.startswith("INCOMPLETE_PROOF_CONTEXT") for x in P.accept_response({k: v for k, v in resp.items() if k != "uncertainty"}, self.req)))
        self.assertFalse(P.present(resp, "VERIFICATION")["ok"])                         # INFERENCE -> VERIFICATION is illegal
        self.assertTrue(P.present(resp, "HYPOTHESIS")["ok"])                            # weakening is legal
        sim = P.make_response(self.req, "P", "SIMULATION", "x", [], {}, "n/a", "P7", "SUCCEEDED", now=T0)
        for target in P.ONTOLOGY:
            if target != "SIMULATION":
                self.assertFalse(P.present(sim, target)["ok"], target)                  # SIMULATION never becomes anything else

    def test_p06_holes_found_by_the_attack_generator_stay_closed(self):
        self.assertEqual(self.accept(dict(self.req, requestId=["list"])), ["MALFORMED_FIELD: requestId"])
        self.assertEqual(self.accept(dict(self.req, sender=["A"])), ["MALFORMED_FIELD: sender"])           # this one crashed before
        self.assertIn("FUTURE_REQUEST", " ".join(self.accept(dict(self.req, issuedAt=T0 + 1000, expiresAt=T0 + 1100))))
        self.assertTrue(any(x.startswith("REQUEST_TOO_LARGE") for x in self.accept(dict(self.req, payload="x" * 300_000))))   # fails, never crashes, on a mutant's acceptance


if __name__ == "__main__":
    unittest.main()
