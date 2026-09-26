"""TRACK 2 §098 offline mode and §064/§091 deterministic replay."""
import copy
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, kernel as K, mission as M, offline as OF, peers as P, recovery as R, replay as RP
from test_mission import envelope_for, step

G = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "act", "purpose": "mission"} for t in ("A", "B", "C")]


class OfflineReplay(unittest.TestCase):
    def setUp(self):
        self.k = K.Kernel(A.Authority(G))
        for t in ("A", "B", "C"):
            self.k.register(P.ExternalService(t, "act"))

    def test_or01_offline_claims_nothing_current_and_executes_nothing(self):
        v = OF.OfflineView(R.snapshot(self.k, [], evidence_refs=["evidence/cleanroom-record.json"]))
        self.assertTrue(all(p["availability"] == "UNKNOWN (offline)" for p in v.peers().values()))
        self.assertEqual(v.evidence()[0]["freshness"], "HISTORICAL")
        d = v.dry_run({"id": "O1", "purpose": "mission", "steps": [step("a", "A"), step("z", "NOWHERE")]})
        self.assertEqual((d["executed"], d["label"][:7], d["blockers"]), (False, "OFFLINE", ["NOT_IN_SNAPSHOT: NOWHERE/act"]))
        self.assertTrue(all(p["authority"] == "UNVERIFIED_OFFLINE" for p in d["plan"]))
        with self.assertRaises(OF.OfflineRefused):
            v.execute()

    def test_or02_a_mission_replays_to_the_identical_outcome_and_tampering_is_named(self):
        self.k.peers["C"].behaviour = "refuse"
        rec = RP.Recorder(self.k)
        mk = lambda mid: M.Mission(mid, "mission", [step("a", "A", consequential=True), step("b", "B", dependsOn=["a"], consequential=True),
                                                    step("c", "C", dependsOn=["b"], consequential=True)])
        original = mk("RP1").run(self.k, envelope_for)
        self.assertEqual(original.state, "PARTIALLY_COMPLETED")
        again = mk("RP2").run(RP.ReplayKernel(copy.deepcopy(rec.log)), envelope_for)
        self.assertEqual(RP.compare(original, again), {"deterministic": True})
        tampered = copy.deepcopy(rec.log)
        tampered[0]["out"]["result"] = "receipt-999"                               # one recorded answer altered
        v = RP.compare(original, mk("RP3").run(RP.ReplayKernel(tampered), envelope_for))
        self.assertEqual((v["deterministic"], v.get("divergence")), (False, ["a"]))      # a failure, never a KeyError


if __name__ == "__main__":
    unittest.main()
