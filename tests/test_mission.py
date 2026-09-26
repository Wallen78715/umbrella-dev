"""TRACK 2 PHASE 5: missions -- validated before running, exact step states, partial completion, compensation after
the fact, no blind retry, idempotent retry without double effects, human approval that cannot be synthesized, budgets."""
import os
import shutil
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL, founder_keys as FK
from umbrella.canonical import canonical
from umbrella.core import authority as A, kernel as K, mission as M, peers as P

SYSTEMS = ("VERIFIER", "EXT_A", "EXT_B", "EXT_C", "SLOW", "PAY", "UNDO")
GRANTS = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "act", "purpose": "mission"} for t in SYSTEMS]
_n = [0]


def envelope_for(mission, step, key):
    _n[0] += 1
    now = time.time()
    return {"requestId": "MREQ-%d" % _n[0], "traceId": mission.id, "correlationId": mission.id, "parentRequest": None,
            "sourceSystem": mission.source, "targetSystem": step["target"], "sourceInstance": "umbrella-1",
            "targetCapability": step["capability"], "principal": "FOUNDER", "purpose": mission.purpose, "protocolVersion": "2.0",
            "schemaVersion": "2.0", "capabilityVersion": "1.0", "createdAt": now, "expiresAt": now + 60, "freshnessCeiling": 30.0,
            "nonce": "MN-%d" % _n[0], "replayToken": "RT", "authorityCeiling": "EXECUTE_WITH_HUMAN_APPROVAL",
            "truthSemantics": "PRESERVE", "provenance": [mission.id], "sensitivity": "INTERNAL", "expectedResponse": "receipt",
            "timeoutMs": step.get("timeoutMs", 2000), "cancellation": "NOT_CANCELLABLE", "idempotencyKey": key, "payload": {}}


def step(sid, target, **kw):
    return dict({"id": sid, "target": target, "capability": "act"}, **kw)


class Missions(unittest.TestCase):
    def setUp(self):
        self.k = K.Kernel(A.Authority(GRANTS))
        self.p = {}
        for sid in SYSTEMS:
            self.p[sid] = P.ExternalService(sid, "act")
            self.k.register(self.p[sid])

    def test_ms01_an_invalid_mission_never_runs(self):
        cyc = M.Mission("M1", "mission", [step("a", "EXT_A", dependsOn=["b"]), step("b", "EXT_B", dependsOn=["a"])]).run(self.k, envelope_for)
        self.assertEqual(cyc.state, "REFUSED")
        self.assertTrue(cyc.reason.startswith("DEADLOCK"))
        bad = M.Mission("M1b", "mission", [step("a", "EXT_A"), step("b", "NOBODY")]).run(self.k, envelope_for)
        self.assertEqual((bad.state, bad.reason[:18]), ("REFUSED", "NO_SUCH_CAPABILITY"))
        self.assertEqual(self.p["EXT_A"].calls, 0)                                   # nothing ran

    def test_ms02_started_is_not_succeeded(self):
        m = M.Mission("M2", "mission", [step("check", "VERIFIER"), step("submit", "EXT_A", dependsOn=["check"], consequential=True)])
        m.run(self.k, envelope_for)
        self.assertEqual(m.state, "COMPLETED")
        self.assertEqual([e["event"] for e in m.steps["submit"]["events"]], ["AUTHORIZED", "STARTED", "RESPONSE", "ACTION_EXECUTED"])

    def test_ms03_two_irreversible_successes_and_one_failure_is_not_failed(self):
        self.p["EXT_C"].behaviour = "refuse"
        comp = {"target": "UNDO", "capability": "act"}
        m = M.Mission("M3", "mission", [step("a", "EXT_A", consequential=True, compensation=comp),
                                          step("b", "EXT_B", dependsOn=["a"], consequential=True),
                                          step("c", "EXT_C", dependsOn=["b"], consequential=True)]).run(self.k, envelope_for)
        self.assertEqual(m.state, "PARTIALLY_COMPLETED")                              # §028
        self.assertIn("['a', 'b']", m.reason)
        m.compensate("a", self.k, envelope_for)
        events = [e["event"] for e in m.steps["a"]["events"]]
        self.assertEqual(events[-2:], ["ACTION_EXECUTED", "COMPENSATION_EXECUTED"])       # §029: history kept

    def test_ms04_an_unknown_outcome_is_never_retried_blindly(self):
        self.p["SLOW"].behaviour, self.p["SLOW"].hang_s = "hang", 0.4
        m = M.Mission("M4", "mission", [step("pay", "SLOW", consequential=True, timeoutMs=100)]).run(self.k, envelope_for)
        self.assertEqual(m.steps["pay"]["state"], "OUTCOME_UNKNOWN")
        self.assertEqual(m.state, "WAITING")
        self.assertEqual(self.p["SLOW"].calls, 1)                                   # §097: not retried
        self.assertEqual(self.p["SLOW"].side_effects, 1)                            # and it DID act

    def test_ms05_a_retry_with_the_same_key_never_doubles_the_effect(self):
        pay = P.ExternalService("PAY", "act", lose_first_response=True)
        self.k.unregister("PAY"); self.k.register(pay)
        m = M.Mission("M5", "mission", [step("pay", "PAY", consequential=True, idempotent=True)]).run(self.k, envelope_for)
        self.assertEqual((m.state, m.steps["pay"]["attempts"]), ("COMPLETED", 2))
        self.assertEqual(pay.side_effects, 1)                                       # §023: the lost answer cost nothing

    def test_ms06_only_a_verified_founder_decision_for_this_step_approves(self):
        d = tempfile.mkdtemp(prefix="mission-keys-")
        self.addCleanup(shutil.rmtree, d, True)
        founder, ai = os.path.join(d, "f.key"), os.path.join(d, "ai.key")
        pub = F.generate_keypair(founder)
        F.generate_keypair(ai)
        reg = {"status": "CONFIGURED", "keys": [{"publicKey": pub, "state": "ACTIVE", "source": "test"}]}

        def decision(key, scope):
            x = {"decisionId": "DEC-" + os.urandom(3).hex(), "authority": "FOUNDER", "decision": "approve", "scope": scope,
                 "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "IRREVERSIBLE",
                 "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
            return {"decision": x, "signature": CL._key(key).sign(canonical(x)).hex()}
        m = M.Mission("M6", "mission", [step("pay", "PAY", consequential=True, approval=True)]).run(self.k, envelope_for)
        self.assertEqual((m.state, self.p["PAY"].calls), ("WAITING", 0))
        self.assertNotEqual(m.approve("pay", decision(ai, {"missionId": "M6", "stepId": "pay"}), reg), [])       # an AI's yes
        self.assertNotEqual(m.approve("pay", decision(founder, {"missionId": "M9", "stepId": "pay"}), reg), [])  # wrong mission
        self.assertEqual(m.approve("pay", decision(founder, {"missionId": "M6", "stepId": "pay"}), reg), [])
        self.assertEqual(m.run(self.k, envelope_for).state, "COMPLETED")

    def test_ms07_a_runaway_mission_expires_on_its_budget(self):
        m = M.Mission("M7", "mission", [step("a", "EXT_A"), step("b", "EXT_B"), step("c", "EXT_C")], max_calls=2).run(self.k, envelope_for)
        self.assertEqual(m.state, "EXPIRED")
        self.assertEqual(self.p["EXT_C"].calls, 0)


if __name__ == "__main__":
    unittest.main()
