"""TRACK 2 PHASE 6: human approval cannot be synthesized, replayed or widened; advice never becomes a decision;
irreversible commands need two distinct confirmations; health is observed, never assumed."""
import os
import shutil
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL
from umbrella.canonical import canonical
from umbrella.core import authority as A, control as C, kernel as K, peers as P


class Control(unittest.TestCase):
    def refused(self, fn, prefix):
        """§075: an acceptance or a wrong kind of error is a FAILURE with a reason, never a crash."""
        try:
            fn()
        except C.ControlRefused as e:
            self.assertTrue(str(e).startswith(prefix), "refused for the wrong reason: %s" % e)
            return
        except Exception as e:                                                    # noqa: BLE001
            self.fail("crashed instead of refusing (%s): %r" % (prefix, e))
        self.fail("ACCEPTED what must be refused (%s)" % prefix)

    def setUp(self):
        d = tempfile.mkdtemp(prefix="control-keys-")
        self.addCleanup(shutil.rmtree, d, True)
        self.founder, self.ai = os.path.join(d, "f.key"), os.path.join(d, "ai.key")
        self.reg = {"status": "CONFIGURED", "keys": [{"publicKey": F.generate_keypair(self.founder), "state": "ACTIVE", "source": "t"}]}
        F.generate_keypair(self.ai)
        self.packet = {"packetId": "PK-1", "missionId": "M-1", "stepId": "pay", "requestedAction": "submit payment 10 EUR",
                       "requestingSystem": "UMBRELLA_KERNEL", "why": "mission step needs a human", "evidence": ["trace:M-1"],
                       "consequences": "money leaves the account", "reversible": False, "expiresAt": time.time() + 60,
                       "alternatives": ["defer", "reject"]}

    def signed(self, key, scope):
        x = {"decisionId": "DEC-" + os.urandom(4).hex(), "authority": "FOUNDER", "decision": "respond", "scope": scope,
             "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "IRREVERSIBLE",
             "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
        return {"decision": x, "signature": CL._key(key).sign(canonical(x)).hex()}

    def test_co01_a_packet_states_its_consequences(self):
        self.assertEqual(C.validate_packet(self.packet), [])
        for k, v in (("consequences", ""), ("reversible", "maybe")):
            with self.subTest(k):
                self.assertNotEqual(C.validate_packet(dict(self.packet, **{k: v})), [])
        bad = dict(self.packet); del bad["alternatives"]
        self.assertIn("MISSING: alternatives", C.validate_packet(bad))

    def test_co02_only_a_verified_human_response_for_this_packet_counts_once(self):
        ap = C.Approvals(self.reg)
        scope = {"packetId": "PK-1", "response": "APPROVE"}
        for resp, why in (({"origin": "AI_SUGGESTION", "kind": "APPROVE", "decision": self.signed(self.founder, scope)}, "NOT_HUMAN"),
                          ({"origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": self.signed(self.ai, scope)}, "UNVERIFIED"),
                          ({"origin": "HUMAN_ENTERED", "kind": "APPROVE",
                            "decision": self.signed(self.founder, {"packetId": "PK-2", "response": "APPROVE"})}, "UNVERIFIED"),
                          ({"origin": "HUMAN_ENTERED", "kind": "APPROVE",
                            "decision": self.signed(self.founder, {"packetId": "PK-1", "response": "REJECT"})}, "UNVERIFIED")):
            with self.subTest(why):
                self.refused(lambda: ap.respond(self.packet, resp), why)
        good = self.signed(self.founder, scope)
        self.assertEqual(ap.respond(self.packet, {"origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": good})["outcome"], "APPROVED")
        self.refused(lambda: ap.respond(dict(self.packet), {"origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": good}),
                     "DECISION_REPLAYED")
        self.refused(lambda: ap.respond(dict(self.packet, expiresAt=time.time() - 1), {
            "origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": self.signed(self.founder, scope)}), "PACKET_EXPIRED")

    def test_co03_advice_never_becomes_the_decision(self):
        rec = C.recommendation("REC-1", "MIND", "approve", "scenario analysis", "medium", ["defer"], ["trace:M-1"])
        self.refused(lambda: C.decide("pay?", ["approve", "reject"], [rec], rec), "A_RECOMMENDATION_IS_NOT_A_DECISION")
        ap = C.Approvals(self.reg)
        scope = {"packetId": "PK-1", "response": "MODIFY", "modification": "pay 5 EUR"}
        res = ap.respond(self.packet, {"origin": "HUMAN_ENTERED", "kind": "MODIFY", "modification": "pay 5 EUR",
                                       "decision": self.signed(self.founder, scope)})
        d = C.decide("pay?", ["approve", "reject"], [rec], res)
        self.assertEqual((d["decider"], d["outcome"], d["modification"], d["recommendations"]), ("FOUNDER", "MODIFIED", "pay 5 EUR", ["REC-1"]))

    def test_co04_an_irreversible_command_needs_two_distinct_confirmations(self):
        cmd = C.Command("CMD-1", "delete archive X", {"archive": "X"}, ["STORAGE"], irreversible=True, expires_at=time.time() + 60)
        first = self.signed(self.founder, {"commandId": "CMD-1", "action": "delete archive X"})
        cmd.confirm(first, self.reg)
        cmd.confirm(first, self.reg)                                                    # the same confirmation twice
        self.assertEqual(cmd.executable()[0], False)
        self.refused(lambda: cmd.confirm(self.signed(self.ai, {"commandId": "CMD-1", "action": "delete archive X"}), self.reg), "UNVERIFIED")
        cmd.confirm(self.signed(self.founder, {"commandId": "CMD-1", "action": "delete archive X"}), self.reg)
        self.assertEqual(cmd.executable(), (True, "CONFIRMED"))

    def test_co05_health_is_observed_never_assumed(self):
        g = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "c", "purpose": "p"} for t in ("QUIET", "UP", "DOWN")]
        k = K.Kernel(A.Authority(g))
        for sid, b in (("QUIET", "ok"), ("UP", "ok"), ("DOWN", "crash")):
            k.register(P.Peer(sid, "PRODUCT", "c", behaviour=b))
        n = time.time()
        for i, t in enumerate(("UP", "DOWN")):
            k.route({"requestId": "H%d" % i, "traceId": "T", "correlationId": "C", "parentRequest": None, "sourceSystem": "UMBRELLA",
                     "targetSystem": t, "sourceInstance": "u", "targetCapability": "c", "principal": "FOUNDER", "purpose": "p",
                     "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1", "createdAt": n, "expiresAt": n + 60,
                     "freshnessCeiling": 30.0, "nonce": "HN%d" % i, "replayToken": "r", "authorityCeiling": "ADVISORY",
                     "truthSemantics": "PRESERVE", "provenance": [], "sensitivity": "INTERNAL", "expectedResponse": "x",
                     "timeoutMs": 2000, "cancellation": "NOT_CANCELLABLE", "idempotencyKey": None, "payload": {}})
        k.unregister("QUIET")
        h = C.health(k)
        self.assertEqual(h["UP"]["availability"], "RESPONDING")
        self.assertEqual(h["DOWN"]["availability"], "FAILING")
        self.assertTrue(h["DOWN"]["lastFailure"].startswith("PEER_CRASHED"))
        self.assertNotIn("QUIET", h)                                                     # never seen, never reported healthy
        k.register(P.Peer("NEW", "PRODUCT", "c"))
        self.assertEqual(C.health(k)["NEW"]["availability"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
