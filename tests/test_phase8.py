"""TRACK 2 PHASE 8: replay protection survives restarts and torn writes; causal order beats arrival order;
cancellation is a request whose answer -- acknowledged, too late or unknown -- is kept, never smoothed over."""
import os
import shutil
import tempfile
import threading
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, envelope as E, kernel as K, mission as M, order as O, peers as P
from test_mission import envelope_for, step

G = [{"principal": "UMBRELLA", "action": "ask", "target": "EXT", "capability": c, "purpose": "mission"} for c in ("act", "cancel")]


def req(nonce, rid):
    now = time.time()
    return {"requestId": rid, "traceId": "T", "correlationId": "C", "parentRequest": None, "sourceSystem": "UMBRELLA",
            "targetSystem": "EXT", "sourceInstance": "u", "targetCapability": "act", "principal": "FOUNDER", "purpose": "mission",
            "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1", "createdAt": now, "expiresAt": now + 60,
            "freshnessCeiling": 30.0, "nonce": nonce, "replayToken": "r", "authorityCeiling": "ADVISORY", "truthSemantics": "PRESERVE",
            "provenance": [], "sensitivity": "INTERNAL", "expectedResponse": "x", "timeoutMs": 2000, "cancellation": "NOT_CANCELLABLE",
            "idempotencyKey": None, "payload": {}}


class Phase8(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="phase8-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_p801_replay_protection_survives_a_restart_and_a_torn_write(self):
        path = os.path.join(self.d, "replay.log")
        self.assertEqual(E.validate_request(req("N1", "R1"), E.DurableReplayGuard(path)), [])
        restarted = E.DurableReplayGuard(path)                                  # a new process, same log
        self.assertEqual(E.validate_request(req("N1", "R2"), restarted), ["REPLAY_NONCE"])
        self.assertEqual(E.validate_request(req("N2", "R1"), restarted), ["DUPLICATE_REQUEST_ID"])
        with open(path, "a") as f:
            f.write('{"key": ["nonce", "UMBRELLA", "N9"')                        # a crash mid-write
        again = E.DurableReplayGuard(path)                                      # loads, skipping only the torn line
        self.assertEqual(E.validate_request(req("N1", "R3"), again), ["REPLAY_NONCE"])
        self.assertEqual(E.validate_request(req("N9", "R9"), again), [])        # the torn key was never recorded
        after = E.DurableReplayGuard(path)                                      # restart AFTER writing past the tear
        self.assertEqual(E.validate_request(req("N9", "R10"), after), ["REPLAY_NONCE"])   # the new key survived

    def test_p802_causal_order_not_arrival_order(self):
        for arrivals in ((("A", ()), ("B", ("A",))), (("B", ("A",)), ("A", ()))):
            box = O.CausalInbox()
            for mid, after in arrivals:
                box.receive(mid, after)
            self.assertEqual(box.log, ["A", "B"])
        box = O.CausalInbox()
        box.receive("C", ("X",))
        self.assertEqual((box.log, box.unresolved()), ([], {"C": ["X"]}))         # never applied to make progress

    def test_p803_cancellation_is_a_request_and_its_answer_is_kept(self):
        k = K.Kernel(A.Authority(G))
        ext = P.ExternalService("EXT", "act", behaviour="hang", hang_s=0.4)      # acts, then goes silent
        k.register(ext)
        m = M.Mission("C1", "mission", [step("pay", "EXT", consequential=True, timeoutMs=100)]).run(k, envelope_for)
        self.assertEqual(m.steps["pay"]["state"], "OUTCOME_UNKNOWN")
        M.cancel(m, k, envelope_for)
        self.assertEqual(m.steps["pay"]["cancel"], "TOO_LATE")
        self.assertEqual(m.state, "PARTIALLY_COMPLETED")                          # it executed: never "cancelled"
        self.assertIn("CANCEL_REQUESTED", m.history)

    def test_p804_a_cancellation_that_wins_the_race_prevents_the_action(self):
        k = K.Kernel(A.Authority(G))
        ext = P.ExternalService("EXT", "act", behaviour="slow_start", hang_s=0.5)  # waits BEFORE acting
        k.register(ext)
        m = M.Mission("C2", "mission", [step("pay", "EXT", consequential=True, timeoutMs=100)]).run(k, envelope_for)
        self.assertEqual(m.steps["pay"]["state"], "OUTCOME_UNKNOWN")
        M.cancel(m, k, envelope_for)                                              # arrives while it waits
        time.sleep(0.6)
        self.assertEqual((m.steps["pay"]["cancel"], m.state, ext.side_effects), ("CANCEL_ACKNOWLEDGED", "CANCELLED", 0))


if __name__ == "__main__":
    unittest.main()
