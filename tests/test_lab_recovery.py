"""RECOVERY DEMONSTRATIONS for the graduation candidates (§209 'recovery behaviour'): state is persisted, a crash is
injected, and the restore either reproduces the state exactly or refuses what it cannot trust.
RECOVERS: umbrella/lab/temporal/engine.py, umbrella/lab/devices/bus.py, umbrella/lab/missions/compiler.py, umbrella/lab/policy/compiler.py"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.devices import bus as B  # noqa: E402
from umbrella.lab.durable.kernel import Crash, DurableMicrokernel  # noqa: E402
from umbrella.lab.missions import compiler as MC  # noqa: E402
from umbrella.lab.policy import compiler as PC  # noqa: E402
from umbrella.lab.temporal.engine import CausalGraph, EventLog  # noqa: E402

T0 = 1_000_000.0


class Recovery(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="recovery-"); self.addCleanup(shutil.rmtree, self.d, True)

    def test_rc01_temporal_belief_survives_a_restart_and_a_torn_tail(self):
        log = EventLog()
        log.append("ASSERT", "captain.connected", {"value": True}, event_time=100)
        log.append("INVALIDATE", "captain.connected", {"why": "stale"}, event_time=200)
        p = os.path.join(self.d, "events.jsonl"); log.save(p)
        with open(p, "a") as f:
            f.write('{"seq": 3, "kind": "ASS')                                                    # a crash mid-append
        restored, report = EventLog.load(p)
        self.assertTrue(report["tornTailDiscarded"])
        self.assertEqual((restored.believed_at(150), restored.believed_at(250)), (log.believed_at(150), log.believed_at(250)))
        self.assertEqual(restored.replay()["digest"], log.replay()["digest"])
        with open(p, "w") as f:
            f.write(json.dumps(dict(log.events[1], seq=2)) + "\n")                                # event 1 lost from the middle
        with self.assertRaisesRegex(ValueError, "EVENT_LOG_GAP"):                                  # the REASON must match (§058): a gap is diagnosed as a gap
            EventLog.load(p)

    def test_rc02_invalidation_survives_a_restore(self):
        g = CausalGraph(); g.add("E", "EVIDENCE"); g.add("claim", "CLAIM", causes=["E"]); g.invalidate("E", at=5, reason="tampered")
        r = CausalGraph.from_json(g.to_json())
        self.assertEqual(r.nodes["claim"]["status"], "INVALIDATED")                              # collapsed certainty stays collapsed
        self.assertEqual(r.dependents("E"), ["claim"])

    def test_rc03_a_device_registry_restores_by_replay_and_refuses_a_tampered_history(self):
        reg = B.DeviceRegistry(); reg.declare("paws", "wearable"); reg.transition("paws", "DEVICE_CONNECTED"); reg.transition("paws", "DEVICE_ATTESTED", evidence={"kind": "attestation"})
        r = B.DeviceRegistry.from_json(reg.to_json())
        self.assertEqual(r.devices["paws"]["state"], "DEVICE_ATTESTED")
        saved = json.loads(reg.to_json()); saved["paws"]["evidence"] = {}                         # the attestation record removed
        with self.assertRaises(B.IllegalDeviceTransition):
            B.DeviceRegistry.from_json(json.dumps(saved))
        saved = json.loads(reg.to_json()); saved["paws"]["history"] = ["DEVICE_UNKNOWN", "DEVICE_ATTESTED"]   # an illegal jump
        with self.assertRaises(B.IllegalDeviceTransition):
            B.DeviceRegistry.from_json(json.dumps(saved))

    def test_rc04_a_compiled_mission_crashed_mid_execution_restores_explainably(self):
        g = PC.compile_policy({"version": "P1", "rules": [{"id": "r", "principal": "A", "may": ["read"], "resources": [], "purposes": ["audit"]}]})
        calls = []
        k = DurableMicrokernel(os.path.join(self.d, "kernel.log"))
        k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=lambda a, r, p: (calls.append(r), {"result": "ok", "sideEffects": "NONE"})[1])
        for gr in MC.grants_from_policy(g, "A", [{"name": n, "action": "read", "purpose": "audit"} for n in ("s1", "s2")], T0):
            k.issue(gr)
        reg = {"s1": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "1"}, "s2": {"peer": "P", "action": "read", "reversibility": "READ_ONLY", "version": "1", "dependsOn": ["s1"]}}
        graph = MC.compile_mission({"purpose": "audit", "type": "READ_ONLY", "requester": "A", "needs": ["s1", "s2"]}, reg, g, T0)
        k.crash_at = "AFTER_EXECUTION_BEFORE_ACK"
        with self.assertRaises(Crash):
            MC.execute(graph, k, g, T0)
        r = DurableMicrokernel.restore(k.wal.path, {"P": lambda a, rr, p: (calls.append(rr), {"result": "ok", "sideEffects": "NONE"})[1]})
        mid = next(iter(r.missions))
        self.assertEqual(r.missions[mid]["state"], "OUTCOME_UNKNOWN")                            # never 'running', never 'succeeded'
        self.assertEqual(len(r.restore_report["uncertainSteps"]), 1)
        self.assertEqual(calls, ["s1"])                                                             # s2 never ran; s1 ran once
        self.assertEqual(r.resolve(mid, "s0")["resolution"], "HUMAN_ESCALATION")                  # no evidence persisted: a human decides

    def test_rc05_a_compiled_policy_is_recomputed_identically(self):
        """A guard is a pure function of its policy document: recovery is recompilation, verified by digest and verdicts."""
        pol = {"version": "P1", "rules": [{"id": "r", "principal": "A", "may": ["read"], "mayNot": ["write"], "resources": [], "purposes": ["audit"]}]}
        g1, g2 = PC.compile_policy(pol), PC.compile_policy(json.loads(json.dumps(pol)))
        self.assertEqual(g1.digest, g2.digest)
        qs = [("A", "read", "x", "audit"), ("A", "write", "x", "audit"), ("B", "read", "x", "audit")]
        self.assertEqual([g1.check(*q, T0) for q in qs], [g2.check(*q, T0) for q in qs])


if __name__ == "__main__":
    unittest.main()
