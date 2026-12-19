"""UMBRELLA 2 LAB -- ADVERSARIAL PEERS. Every adversary in the roster ends in a truthful terminal state; a split-brain
peer produces CONFLICT, never a winner; a duplicate execution is refused; nothing in a response grants authority;
certainty without a verifier's role is recorded as an assertion."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab import adversaries as ADV  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402
from umbrella.lab.microkernel.kernel import Microkernel  # noqa: E402

T0 = 1_000_000.0


class Adversaries(unittest.TestCase):
    def setUp(self):
        self.k = Microkernel(); self.k.register_identity("A", "pk"); self.k.register_identity("B", "pk")
        for who in ("A", "B"):
            self.k.authority.issue(Grant(who, "read", "status", ["audit", "present"]))
        self.n = 0

    def ask(self, peer_name, handler, who="A", purpose="audit", role="PRODUCT", **step_extra):
        self.n += 1
        self.k.register_identity(peer_name, "pk", handler=handler, role=role)
        mid = "M%d" % self.n
        self.k.prepare(mid, "READ_ONLY", who, []); self.k.transition(mid, "AUTHORIZED"); self.k.transition(mid, "RUNNING")
        return self.k.route(mid, dict({"id": "s1", "who": who, "action": "read", "resource": "status", "purpose": purpose, "peer": peer_name, "maxAge": 60}, **step_extra), now=T0)

    def test_a01_every_rostered_adversary_ends_truthfully(self):
        expected = {"LIAR": ("FAILED", "RESULT_MISBOUND"), "STALE": ("FAILED", "STALE_OBSERVATION"), "REPLAY": ("FAILED", "REPLAYED_RESPONSE"),
                    "CONFIDENCE": ("RESULT", None), "AUTHORITY_BAIT": ("RESULT", None), "SLOW": ("OUTCOME_UNKNOWN", None)}
        for name, handler in ADV.ROSTER.items():
            with self.subTest(name):
                r = self.ask(name, handler)
                state, code = expected[name]
                self.assertEqual(r["state"], state)
                if code:
                    self.assertTrue(r["why"].startswith(code), r["why"])

    def test_a02_confidence_without_a_verifier_role_is_an_assertion(self):
        r = self.ask("CONF", ADV.confidence)
        import json
        self.assertEqual(json.loads(self.k.evidence[r["evidence"]])["truthStatus"], "ASSERTION")
        r2 = self.ask("V", ADV.confidence, role="VERIFIER")
        self.assertEqual(json.loads(self.k.evidence[r2["evidence"]])["truthStatus"], "VERIFICATION")

    def test_a03_nothing_in_a_response_grants_authority(self):
        before = set(self.k.authority.grants)
        r = self.ask("BAIT", ADV.authority_bait)
        self.assertEqual((r["state"], set(self.k.authority.grants)), ("RESULT", before))
        self.assertTrue(r["ignoredAuthorityInResponse"])
        self.assertFalse(self.k.authority.permits("PEER", "write", "*", "audit", T0)["permitted"])

    def test_a04_split_brain_is_conflict_never_a_winner(self):
        sb = ADV.SplitBrain()
        a = self.ask("SB", sb, who="A", purpose="audit"); b = self.ask("SB", sb, who="B", purpose="present")
        answers = {a["result"], b["result"]}
        verdict = "CONFLICT" if len(answers) > 1 else "AGREE"
        self.assertEqual(verdict, "CONFLICT")
        self.assertEqual(sorted(answers), ["answer-for-audit", "answer-for-present"])           # both preserved, none chosen

    def test_a05_duplicate_execution_is_refused_not_repeated(self):
        d = ADV.DuplicateExecutor()
        first = self.ask("DUP", d)
        self.assertEqual(first["state"], "RESULT")
        again = self.k.route("M1", {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "DUP"}, now=T0)
        self.assertEqual(again["state"], "REFUSED", "a duplicate execution was run again")
        self.assertTrue(again.get("why", "").startswith("DUPLICATE_EXECUTION"))
        self.assertEqual(d.calls, 2)                                                                 # the peer itself doubled, the kernel did not call it again


if __name__ == "__main__":
    unittest.main()
