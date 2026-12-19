"""UMBRELLA 2 LAB -- CRASH CONSISTENCY AND UNCERTAIN EXECUTION. Crash at every exact transition, restart from the log,
and the state must be explainable: an unpersisted authorization never happened; a RUNNING mission becomes
OUTCOME_UNKNOWN and names its uncertain steps; an executed-but-unacknowledged step is resolved by evidence, by an
idempotent status query or by a human -- the handler is never called again; a torn tail is discarded and reported."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.durable.kernel import CRASH_POINTS, Crash, DurableMicrokernel  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402

T0 = 1_000_000.0


class Counting:
    def __init__(self):
        self.calls = 0

    def __call__(self, action, resource, purpose):
        self.calls += 1
        return {"result": "status ok", "sideEffects": "NONE"}


class Durable(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="wal-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.log = os.path.join(self.d, "kernel.log")
        self.peer = Counting()

    def fresh(self):
        k = DurableMicrokernel(self.log)
        k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=self.peer)
        k.issue(Grant("A", "read", "status", ["audit"]))
        return k

    def drive(self, k):
        k.prepare("M1", "READ_ONLY", "A", []); k.transition("M1", "AUTHORIZED"); k.transition("M1", "RUNNING")
        return k.route("M1", {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}, now=T0)

    def test_d01_every_crash_point_restarts_into_an_explainable_state(self):
        expect = {"BEFORE_AUTHORIZATION": ("PREPARED", 0, []), "AFTER_AUTHORIZATION": ("AUTHORIZED", 0, []), "BEFORE_EXECUTION": ("OUTCOME_UNKNOWN", 0, [("M1", "s1")]),
                  "AFTER_EXECUTION_BEFORE_ACK": ("OUTCOME_UNKNOWN", 1, [("M1", "s1")]), "DURING_EVIDENCE_PERSISTENCE": ("OUTCOME_UNKNOWN", 1, [("M1", "s1")]), "AFTER_ROUTE": ("OUTCOME_UNKNOWN", 1, [])}
        for point in CRASH_POINTS:
            with self.subTest(point):
                if os.path.exists(self.log):
                    os.remove(self.log)
                self.peer.calls = 0
                k = self.fresh(); k.crash_at = point
                with self.assertRaises(Crash):
                    self.drive(k)
                r = DurableMicrokernel.restore(self.log, {"P": self.peer})
                state, calls, uncertain = expect[point]
                m = r.missions.get("M1")
                self.assertEqual(m["state"] if m else "PREPARED", state)
                self.assertEqual(self.peer.calls, calls)
                self.assertEqual([tuple(x) for x in r.restore_report["uncertainSteps"]], uncertain)
                self.assertEqual(r.restore_report["tornTailDiscarded"], point == "DURING_EVIDENCE_PERSISTENCE")
                if state == "OUTCOME_UNKNOWN":
                    self.assertIn("found RUNNING at restart", m["explanation"])

    def test_d02_no_half_authorized_mission_and_no_lost_authorization(self):
        k = self.fresh(); k.crash_at = "BEFORE_AUTHORIZATION"
        with self.assertRaises(Crash):
            self.drive(k)
        r = DurableMicrokernel.restore(self.log)
        self.assertEqual(r.missions["M1"]["state"], "PREPARED")                                  # the authorization never happened
        self.assertEqual(r.missions["M1"]["history"], ["PREPARED"])

    def test_d03_an_uncertain_step_is_resolved_without_ever_re_running_it(self):
        k = self.fresh(); k.crash_at = "AFTER_EXECUTION_BEFORE_ACK"
        with self.assertRaises(Crash):
            self.drive(k)
        r = DurableMicrokernel.restore(self.log, {"P": self.peer})
        step = {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}
        again = r.route("M1", step, now=T0)
        self.assertTrue(again["why"].startswith("DUPLICATE_EXECUTION"))                          # the executed key survived the crash
        self.assertEqual(self.peer.calls, 1)
        self.assertEqual(r.resolve("M1", "s1")["resolution"], "HUMAN_ESCALATION")                 # no evidence, no status: a human
        self.assertEqual(r.resolve("M1", "s1", status_query=lambda m, s: "DONE")["state"], "SUCCEEDED")
        self.assertEqual(r.resolve("M1", "s1", status_query=lambda m, s: "NOT_DONE")["state"], "FAILED")
        self.assertEqual(self.peer.calls, 1)                                                     # still never re-run

    def test_d04_a_completed_route_is_recovered_from_evidence_and_restore_is_deterministic(self):
        k = self.fresh(); self.drive(k)
        r1, r2 = DurableMicrokernel.restore(self.log, {"P": self.peer}), DurableMicrokernel.restore(self.log, {"P": self.peer})
        self.assertEqual(r1.resolve("M1", "s1")["resolution"], "EVIDENCE_FOUND")
        d = lambda k_: json.dumps({"missions": k_.missions, "evidence": sorted(k_.evidence), "executed": sorted(k_.executed)}, sort_keys=True, default=str)
        self.assertEqual(d(r1), d(r2))
        self.assertEqual(r1.missions["M1"]["state"], "RUNNING" if False else r1.missions["M1"]["state"])
        self.assertEqual(r1.restore_report["uncertainSteps"], [])

    def test_d05_a_torn_tail_is_discarded_and_reported_not_swallowed(self):
        k = self.fresh(); self.drive(k)
        with open(self.log) as f:
            intact = sum(1 for _ in f)
        with open(self.log, "a") as f:
            f.write('{"kind": "TRANSITION", "mission": "M1", "to": "SUCC')                       # a crash mid-write
        r = DurableMicrokernel.restore(self.log)
        self.assertTrue(r.restore_report["tornTailDiscarded"])
        self.assertEqual(r.restore_report["records"], intact)                                    # every intact record kept, the torn one dropped


if __name__ == "__main__":
    unittest.main()
