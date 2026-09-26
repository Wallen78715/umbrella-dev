"""TRACK 2 PHASE 10: snapshots are atomic and sealed; restore is neither authorization nor forgetting; recovered
missions wait for review; a catastrophic reset needs the Founder and keeps the evidence."""
import json
import os
import shutil
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL
from umbrella.canonical import canonical
from umbrella.core import authority as A, control as C, kernel as K, mission as M, peers as P, recovery as R
from test_mission import envelope_for, step

G = [{"principal": "UMBRELLA", "action": "ask", "target": "EXT", "capability": c, "purpose": "mission"} for c in ("act", "cancel")]


class Recovery(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="recovery-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.fk, self.ak = os.path.join(self.d, "f.key"), os.path.join(self.d, "a.key")
        self.reg = {"status": "CONFIGURED", "keys": [{"publicKey": F.generate_keypair(self.fk), "state": "ACTIVE", "source": "t"}]}
        F.generate_keypair(self.ak)
        self.k = K.Kernel(A.Authority(G))
        self.k.register(P.ExternalService("EXT", "act"))
        self.path = os.path.join(self.d, "federation.snapshot")

    def signed(self, key, scope):
        x = {"decisionId": "DEC-" + os.urandom(4).hex(), "authority": "FOUNDER", "decision": "ok", "scope": scope,
             "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "IRREVERSIBLE",
             "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
        return {"decision": x, "signature": CL._key(key).sign(canonical(x)).hex()}

    def refused(self, fn, exc, prefix=""):
        try:
            fn()
        except exc as e:
            self.assertTrue(str(e).startswith(prefix), str(e))
            return
        except Exception as e:                                                   # noqa: BLE001
            self.fail("crashed instead of refusing: %r" % e)
        self.fail("ACCEPTED what must be refused")

    def test_rc01_an_interrupted_write_leaves_the_previous_snapshot(self):
        first = R.snapshot(self.k, [], now=1000.0)
        R.write_atomic(self.path, first)
        second = R.snapshot(self.k, [], now=2000.0)
        with self.assertRaises(OSError):
            R.write_atomic(self.path, second, _crash_before_rename=True)
        self.assertEqual(R.load(self.path)["takenAt"], 1000.0)                    # the old one, whole

    def test_rc02_a_tampered_or_torn_snapshot_is_refused_whole(self):
        R.write_atomic(self.path, R.snapshot(self.k, []))
        with open(self.path) as f:
            text = f.read()
        with open(self.path, "w") as f:
            f.write(text.replace('"historical": true', '"historical": false'))
        self.refused(lambda: R.load(self.path), R.SnapshotCorrupt, "snapshot digest mismatch")
        with open(self.path, "w") as f:
            f.write(text[: len(text) // 2])
        self.refused(lambda: R.load(self.path), R.SnapshotCorrupt, "unreadable snapshot")

    def test_rc03_restore_is_neither_authorization_nor_forgetting(self):
        m = M.Mission("RM1", "mission", [step("pay", "EXT", consequential=True, approval=True)]).run(self.k, envelope_for)
        self.assertEqual(m.approve("pay", self.signed(self.fk, {"missionId": "RM1", "stepId": "pay"}), self.reg), [])
        ap = C.Approvals(self.reg)
        packet = {"packetId": "PK-R", "missionId": "RM1", "stepId": "pay", "requestedAction": "pay", "requestingSystem": "K",
                  "why": "w", "evidence": [], "consequences": "money", "reversible": False, "expiresAt": time.time() + 60,
                  "alternatives": []}
        used = self.signed(self.fk, {"packetId": "PK-R", "response": "APPROVE"})
        ap.respond(packet, {"origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": used})
        R.write_atomic(self.path, R.snapshot(self.k, [m], ap))
        state = R.restore(R.load(self.path))
        self.assertEqual(state["peers"]["EXT"]["state"], "KNOWN_NOT_CONNECTED")        # configuration is not connection
        rm = state["missions"][0]
        self.assertEqual((rm.approvals, rm.revalidate, rm.state), ({}, ["pay"], "RECOVERED_NEEDS_REVIEW"))
        ap2 = C.Approvals(self.reg)
        ap2.spent |= state["spentDecisions"]
        self.refused(lambda: ap2.respond(packet, {"origin": "HUMAN_ENTERED", "kind": "APPROVE", "decision": used}),
                     C.ControlRefused, "DECISION_REPLAYED")                           # restore did not forget
        fresh = K.Kernel(A.Authority(G))                                                 # a restored federation
        self.assertEqual(rm.run(fresh, envelope_for).state, "RECOVERED_NEEDS_REVIEW")    # never resumes by itself

    def test_rc04_a_recovered_unknown_outcome_is_not_rerun_after_review(self):
        ext = P.ExternalService("SLOWX", "act", behaviour="hang", hang_s=0.3)
        k = K.Kernel(A.Authority([{"principal": "UMBRELLA", "action": "ask", "target": "SLOWX", "capability": "act", "purpose": "mission"}]))
        k.register(ext)
        m = M.Mission("RM2", "mission", [step("pay", "SLOWX", consequential=True, timeoutMs=50)]).run(k, envelope_for)
        R.write_atomic(self.path, R.snapshot(k, [m]))
        rm = R.restore(R.load(self.path))["missions"][0]
        self.refused(lambda: R.resume(rm, self.signed(self.ak, {"missionId": "RM2", "action": "RESUME_AFTER_RECOVERY"}), self.reg),
                     R.RecoveryRefused, "UNVERIFIED")
        R.resume(rm, self.signed(self.fk, {"missionId": "RM2", "action": "RESUME_AFTER_RECOVERY"}), self.reg)
        time.sleep(0.35)
        k.register(ext) if "SLOWX" not in k.peers else None
        rm.run(k, envelope_for)
        self.assertEqual((rm.steps["pay"]["state"], ext.side_effects), ("OUTCOME_UNKNOWN", 1))  # not executed twice

    def test_rc05_a_catastrophic_reset_needs_the_founder_and_keeps_the_evidence(self):
        state = R.restore(R.snapshot(self.k, [], evidence_refs=["evidence/cleanroom-record.json"]))
        state["spentDecisions"].add("DEC-OLD")
        self.refused(lambda: R.catastrophic_reset(state, self.signed(self.ak, {"action": "CATASTROPHIC_RESET"}), self.reg),
                     R.RecoveryRefused, "CATASTROPHIC_RESET needs")
        out = R.catastrophic_reset(state, self.signed(self.fk, {"action": "CATASTROPHIC_RESET"}), self.reg)
        self.assertEqual((out["missions"], out["evidenceRefs"]), ([], ["evidence/cleanroom-record.json"]))
        self.assertIn("DEC-OLD", out["spentDecisions"])
        self.assertEqual(out["audit"][-1]["event"], "CATASTROPHIC_RESET")


if __name__ == "__main__":
    unittest.main()
