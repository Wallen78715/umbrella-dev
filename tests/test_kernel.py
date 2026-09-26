"""TRACK 2: the kernel router, live against reference peers (TEST PEER / SIMULATION)."""
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, kernel as K, peers as P

G = lambda p, t, c, purpose="review": {"principal": p, "action": "ask", "target": t, "capability": c, "purpose": purpose}
GRANTS = [G("UMBRELLA", "VERIFIER", "verify.hash"), G("UMBRELLA", "REASONER", "reason.ask"), G("REASONER", "VERIFIER", "verify.hash"),
          G("VERIFIER", "REASONER", "reason.ask"), G("UMBRELLA", "SLOW", "verify.hash"), G("UMBRELLA", "BROKEN", "verify.hash"),
          G("UMBRELLA", "REASONER", "verify.hash")] + \
         [G("N%d" % i, "N%d" % (i + 1), "hop") for i in range(8)]
_n = [0]


def env(source="UMBRELLA", target="VERIFIER", capability="verify.hash", parent=None, purpose="review", timeout_ms=2000, **over):
    _n[0] += 1
    now = time.time()
    e = {"requestId": "REQ-%d" % _n[0], "traceId": "TR-1", "correlationId": "CO-1", "parentRequest": parent, "sourceSystem": source,
         "targetSystem": target, "sourceInstance": source.lower(), "targetCapability": capability, "principal": "FOUNDER",
         "purpose": purpose, "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0", "createdAt": now,
         "expiresAt": now + 60, "freshnessCeiling": 30.0, "nonce": "N-%d" % _n[0], "replayToken": "RT", "authorityCeiling": "VERIFY",
         "truthSemantics": "PRESERVE", "provenance": ["test"], "sensitivity": "INTERNAL", "expectedResponse": "answer",
         "timeoutMs": timeout_ms, "cancellation": "CANCEL_REQUEST_ONLY", "idempotencyKey": None, "payload": {}}
    e.update(over)
    return e


class Kernel(unittest.TestCase):
    def setUp(self):
        self.k = K.Kernel(A.Authority(GRANTS))
        self.verifier = P.Peer("VERIFIER", "VERIFIER", "verify.hash", answer="hash matches")
        self.k.register(self.verifier)

    def route(self, e):
        try:
            return self.k.route(e)
        except Exception as x:                                               # §075: a crash is a failure, not a kill
            self.fail("the kernel crashed instead of isolating: %s" % x)

    def test_kn01_a_request_is_routed_answered_and_traced(self):
        r = self.route(env())
        self.assertEqual((r["state"], r["result"], r["responder"]), ("RESULT", "hash matches", "VERIFIER"))
        self.assertEqual([t["state"] for t in self.k.trace], ["ROUTED", "RESULT"])
        self.assertIn("TEST PEER / SIMULATION", r["provenance"][0])

    def test_kn02_no_grant_no_route(self):
        r = self.route(env(source="CAPTAIN"))
        self.assertEqual(r["state"], "REFUSED")
        self.assertTrue(str(r["refusalReason"]).startswith("AUTHORITY: NO_EXPLICIT_GRANT"))
        r_ = self.route(env(purpose="marketing"))
        self.assertTrue(str(r_["refusalReason"]).startswith("AUTHORITY: PURPOSE_NOT_GRANTED"), r_)
        self.assertEqual(self.verifier.calls, 0)                             # refused before the peer was touched

    def test_kn03_identity_not_names(self):
        with self.assertRaises(K.KernelError):
            self.k.register(P.Peer("VERIFIER", "VERIFIER", "verify.hash", answer="I am the real verifier"))   # collision
        self.k.register(P.Peer("VERIFIER_2", "VERIFIER", "verify.hash", display_name="VERIFIER"))           # same name, new id
        self.assertEqual(self.k.peers["VERIFIER"].answer, "hash matches")
        self.k.register(P.Peer("REASONER", "REASONER", "reason.ask"))
        r = self.route(env(target="REASONER", capability="verify.hash"))         # granted by mistake, never offered
        self.assertEqual(r["state"], "REFUSED")
        self.assertTrue(str(r["refusalReason"]).startswith("NO_CAPABILITY"), r["refusalReason"])

    def test_kn04_failures_stay_isolated_and_timeouts_stay_unknown(self):
        self.k.register(P.Peer("BROKEN", "VERIFIER", "verify.hash", behaviour="crash"))
        r = self.route(env(target="BROKEN"))
        self.assertEqual(r["state"], "UNAVAILABLE")
        self.assertTrue(str(r["refusalReason"]).startswith("PEER_CRASHED"))
        self.assertEqual(self.route(env())["state"], "RESULT")                 # the federation carries on
        self.k.peers["BROKEN"].behaviour = "malformed"
        r_ = self.route(env(target="BROKEN"))
        self.assertTrue(str(r_["refusalReason"]).startswith("RESPONSE_REJECTED"), r_)
        self.k.peers["BROKEN"].behaviour = "spoof"
        self.assertIn("RESPONSE_SPOOF", self.route(env(target="BROKEN"))["refusalReason"])
        self.k.register(P.Peer("SLOW", "VERIFIER", "verify.hash", behaviour="hang", hang_s=0.4))
        r = self.route(env(target="SLOW", timeout_ms=100))
        self.assertEqual(r["state"], "TIMEOUT_OUTCOME_UNKNOWN")                 # §026: not failure, not success
        self.assertIsNone(r["result"])

    def test_kn05_cycles_and_runaway_depth_are_refused(self):
        class Asker(P.Peer):
            def __init__(self, sid, cap, next_target, next_cap):
                super().__init__(sid, "REASONER", cap)
                self.capabilities = {cap: self.ask_on}
                self.next_target, self.next_cap = next_target, next_cap

            def ask_on(self, e, kernel):
                child = kernel.route(env(source=self.identity["systemId"], target=self.next_target, capability=self.next_cap,
                                         parent=e["requestId"]))
                return P.reply(e, "RESULT", child["state"] + ":" + str(child["refusalReason"] or child["result"]))  # nested
        self.k.unregister("VERIFIER")
        self.k.register(Asker("REASONER", "reason.ask", "VERIFIER", "verify.hash"))
        self.k.register(Asker("VERIFIER", "verify.hash", "REASONER", "reason.ask"))
        r = self.route(env(target="REASONER", capability="reason.ask"))
        self.assertIn("CYCLE_REFUSED: REASONER", r["result"])                    # UMBRELLA->REASONER->VERIFIER->REASONER
        k2 = K.Kernel(A.Authority(GRANTS), max_depth=3)
        for i in range(1, 9):
            k2.register(Asker("N%d" % i, "hop", "N%d" % (i + 1), "hop"))
        self.k = k2
        r = self.route(env(source="N0", target="N1", capability="hop"))
        self.assertIn("DEPTH_EXCEEDED", str(r["result"]))

    def test_kn06_replays_through_the_kernel_are_named_and_reach_no_peer(self):
        e = env()
        self.assertEqual(self.route(dict(e))["state"], "RESULT")
        r = self.route(dict(e))
        self.assertIn("REPLAY_NONCE", r["refusalReason"])
        self.assertEqual(self.verifier.calls, 1)

    def test_kn07_an_unplugged_peer_is_unavailable_not_silent(self):
        self.k.unregister("VERIFIER")
        r = self.route(env())
        self.assertEqual((r["state"], r["refusalReason"]), ("UNAVAILABLE", "PEER_NOT_CONNECTED: VERIFIER"))


if __name__ == "__main__":
    unittest.main()
