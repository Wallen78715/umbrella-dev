"""UMBRELLA 2 LAB -- TEMPORAL / CAUSAL ENGINE. Clocks are distinct; stale is never current; causal order beats wall
clock; invalidated evidence collapses every derived conclusion; what was believed at t is reconstructed from the log,
not from the present; determinism is claimed only when every non-deterministic step is fully recorded; the recorder is
bounded and never keeps a payload."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.temporal.engine import CausalGraph, EventLog, FlightRecorder, truth_at  # noqa: E402


class Temporal(unittest.TestCase):
    def test_t01_clocks_are_distinct_and_stale_is_never_current(self):
        s = {"eventTime": 100, "observationTime": 110, "verifiedUntil": 200, "expiration": 300}
        self.assertTrue(truth_at(s, 90).startswith("UNKNOWN_AT_T"))
        self.assertEqual(truth_at(s, 105), "TRUE_AT_T_BUT_NOT_YET_OBSERVED")
        self.assertEqual(truth_at(s, 150), "VERIFIED_UNTIL_T")
        self.assertTrue(truth_at(s, 250).startswith("STALE_AFTER_T"))
        self.assertTrue(truth_at(s, 300).startswith("UNKNOWN_AFTER_T"))
        self.assertNotIn("VERIFIED", truth_at(s, 250))

    def test_t02_causal_order_beats_wall_clock_and_why_dependents_answer(self):
        g = CausalGraph()
        g.add("cmd", "COMMAND", receiptTime=50)
        g.add("approval", "APPROVAL", causes=["cmd"], receiptTime=40)          # received BEFORE its cause (reordered packet)
        g.add("mission", "MISSION", causes=["approval"], receiptTime=30)
        g.add("evidence", "EVIDENCE", causes=["mission"], receiptTime=20)
        g.add("claim", "CLAIM", causes=["evidence"], receiptTime=10)
        self.assertEqual(g.causal_order(["claim", "cmd", "evidence"]), ["cmd", "evidence", "claim"])
        self.assertEqual(g.why("claim"), ["cmd", "approval", "mission", "evidence"])
        self.assertEqual(g.dependents("approval"), ["mission", "evidence", "claim"])

    def test_t03_invalidated_evidence_collapses_everything_derived_from_it(self):
        g = CausalGraph()
        g.add("E", "EVIDENCE"); g.add("claim", "CLAIM", causes=["E"]); g.add("decision", "DECISION", causes=["claim"]); g.add("stmt", "STATEMENT", causes=["decision"]); g.add("other", "CLAIM")
        collapsed = g.invalidate("E", at=500, reason="artefact tampered")
        self.assertEqual(collapsed, ["claim", "decision", "stmt"])
        self.assertTrue(all(g.nodes[n]["status"] == "INVALIDATED" for n in ["E", "claim", "decision", "stmt"]))
        self.assertEqual(g.nodes["other"]["status"], "VALID")

    def test_t04_what_was_believed_then_is_not_what_is_known_now(self):
        log = EventLog()
        log.append("ASSERT", "captain.connected", {"value": True}, event_time=100)
        log.append("INVALIDATE", "captain.connected", {"why": "stale"}, event_time=200)
        self.assertEqual(log.believed_at(150)["captain.connected"]["status"], "BELIEVED")
        self.assertEqual(log.believed_at(250)["captain.connected"]["status"], "INVALIDATED")
        self.assertEqual(log.believed_at(50), {})

    def test_t05_replay_is_deterministic_only_when_nondeterminism_is_fully_recorded(self):
        log = EventLog()
        log.append("ASSERT", "x", {"v": 1}, event_time=1)
        a, b = log.replay(), log.replay()
        self.assertTrue(a["deterministic"] and a["digest"] == b["digest"])
        log.append("NONDETERMINISTIC", "reasoning", {"model": "m", "version": "1", "input": "q", "parameters": {"t": 0}, "output": "likely x"}, event_time=2)
        self.assertTrue(log.replay()["deterministic"])
        log.append("NONDETERMINISTIC", "reasoning2", {"model": "m", "output": "?"}, event_time=3)          # input and parameters not recorded
        r = log.replay()
        self.assertFalse(r["deterministic"])
        self.assertEqual(r["unrecordedNondeterminism"], ["reasoning2"])

    def test_t06_the_flight_recorder_is_bounded_payload_free_and_tamper_evident(self):
        fr = FlightRecorder(capacity=3)
        for i in range(5):
            fr.record(requestId="R%d" % i, route="A->B", policyDecision="ALLOW", responseClass="RESULT", evidenceRefs=["sha256:x"], executionState="SUCCEEDED", payload={"secret": "the-butler"})
        self.assertEqual(len(fr.records), 3)
        self.assertNotIn("the-butler", str(fr.records))
        self.assertTrue(all("payloadSha256" in r for r in fr.records))
        self.assertTrue(fr.verify())
        fr.records[1]["responseClass"] = "REFUSED"
        self.assertFalse(fr.verify())


if __name__ == "__main__":
    unittest.main()
