"""EXPERIMENT 02 with the REAL Captain Mind (CM-04B), onboarded read-only. Captain's own capability truth decides
what Captain can do; nothing speaks for Captain; the synthetic communicator stays labelled synthetic."""
import os
import signal
import subprocess
import tempfile
import unittest

from harness import Rig, CAPTAIN_ROOT, frozen_identity
from umbrella import manifests as M
from umbrella.federation.captain import CaptainMindAdapter
from umbrella.federation.journey import Federation, build_packet


class Captain(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def captain(self, manifest=None):
        a = CaptainMindAdapter(CAPTAIN_ROOT, tempfile.mkdtemp(prefix="captain-state-"))
        if manifest is not None:
            a.manifest = manifest
        self.cleanup.append(a.disconnect)
        return a

    def test_c01_the_real_captain_connects_read_only_and_reports_itself(self):
        a = self.captain()
        self.assertEqual(a.connect()["state"], "CONNECTED")
        out, _ = a.status()
        st = out["output"]
        self.assertEqual(out["candidate"], M.CAPTAIN_MIND_MANIFEST["candidateIdentity"]["commit"])
        self.assertEqual(st["layers"]["CAPTAIN_VOICE"], "NOT CONNECTED")
        self.assertEqual(st["capabilities"]["captain_voice"]["state"], "NOT CONNECTED")
        self.assertGreater(st["audit_entries"], 0)                       # Captain's own chain verified by Captain

    def test_c02_onboarding_is_read_only(self):
        before = frozen_identity(CAPTAIN_ROOT)
        a = self.captain()
        a.connect()
        from umbrella.rpc import WorkerProtocolError
        for op in ("execute", "command", "run"):
            with self.subTest(op), self.assertRaises(WorkerProtocolError):
                a.call(op, {"text": "do something", "actor": "EBRAHIM"})    # no command channel exists
        self.assertEqual(frozen_identity(CAPTAIN_ROOT), before)            # the frozen checkout is untouched
        self.assertEqual(before["status"], "")

    def test_c03_experiment_02_captain_decides_what_captain_can_do(self):
        g = Rig()
        self.cleanup.append(g.destroy)
        s, _ = g.open_session()
        f = Federation(os.path.join(g.dir, "fed"))
        self.cleanup.append(f.stop)
        a = self.captain()
        a.connect()
        caps = f.capabilities(g.u, a)
        self.assertEqual((caps["CAPTAIN_MIND"], caps["CAPTAIN_COMMUNICATION"]), ("CONNECTED_READONLY", "NOT_CONNECTED"))
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "briefing", "withVerification": True},
                   session=s, capability="mind.ask")
        p = f.explain(build_packet(r, "briefing"))
        p["captain"] = f.captain_line(a)
        self.assertIn("communication NOT_CONNECTED", p["captain"])
        self.assertIn("CAPTAIN_VOICE=NOT CONNECTED", p["captain"])
        self.assertEqual(p["explanation"]["by"], "TEST-COMMUNICATOR-A")  # the explainer is, and says it is, synthetic
        a.disconnect()
        self.assertEqual(f.capabilities(g.u, a)["CAPTAIN_COMMUNICATION"], "UNKNOWN")   # gone: unknown, not assumed
        self.assertIn("nothing is said on Captain's behalf", f.captain_line(a))

    def test_c04_a_different_captain_is_refused(self):
        wrong = M.get("CAPTAIN_MIND")
        wrong["candidateIdentity"]["tree"] = "0" * 40
        a = self.captain(manifest=wrong)
        self.assertEqual(a.connect()["state"], "INCOMPATIBLE")


if __name__ == "__main__":
    unittest.main()
