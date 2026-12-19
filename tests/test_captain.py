"""EXPERIMENT 02 with the REAL Captain Mind (CM-04B), onboarded read-only. Captain's own capability truth decides
what Captain can do; nothing speaks for Captain; the synthetic communicator stays labelled synthetic."""
import os
import signal
import subprocess
import tempfile
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, CAPTAIN_ROOT, frozen_identity
from umbrella import manifests as M
from umbrella.federation.captain import CaptainMindAdapter
from umbrella.federation.journey import Federation, build_packet


@needs('captain_mind', 'mind', 'mind_bundle')
class Captain(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def captain(self, manifest=None):
        state = tempfile.mkdtemp(prefix="captain-state-")
        import shutil
        self.cleanup.append(lambda: shutil.rmtree(state, ignore_errors=True))    # F-U89
        a = CaptainMindAdapter(CAPTAIN_ROOT, state)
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


    def lab(self):
        from umbrella.rpc import Worker
        w = Worker(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "umbrella", "workers",
                                "captain_lab_host.py"), {"UMBRELLA_CAPTAIN_ROOT": CAPTAIN_ROOT, "PYTHONDONTWRITEBYTECODE": "1"})
        self.cleanup.append(w.stop)
        return w

    def test_c05_x03_captain_explains_and_keeps_advice_below_verified(self):
        from umbrella.lab import captain_explain as CX
        before = frozen_identity(CAPTAIN_ROOT)
        g = Rig()
        self.cleanup.append(g.destroy)
        s, _ = g.open_session()
        r = g.send("REASONING_REQUEST", "founder", {"workspace": "w1", "question": "what is the coverage status?",
                                                    "withVerification": True}, session=s, capability="mind.ask")
        p = build_packet(r, "what is the coverage status?")
        res, _ = self.lab().call("explain_packet", {"claims": CX.specs(p)})
        e = res["explanations"]
        self.assertEqual((e["A"]["strength"], e["A"]["am_i_sure"]), ("VERIFIED", True))     # provenance: verified
        self.assertNotIn(e["B"]["strength"], ("VERIFIED", "PROVEN", "PROVEN_WITH_LIMITATION"))  # advice: never
        self.assertIs(e["B"]["am_i_sure"], False)
        self.assertEqual(e["B"]["claim_type"], "EXTERNAL_CLAIM")                              # INFERRED != OBSERVED
        self.assertEqual(res["unknowns"], len(p["unknowns"]))                                 # UNKNOWN stays UNKNOWN
        self.assertTrue(all(e[k]["claim_type"] == "UNKNOWN" for k in e if k.startswith("U")))
        self.assertEqual(frozen_identity(CAPTAIN_ROOT), before)

    def test_c06_x03_without_whiteboxx_captain_is_sure_of_nothing(self):
        from umbrella.lab import captain_explain as CX
        import test_degraded as TD
        g = Rig()
        self.cleanup.append(g.destroy)
        g.u.disconnect("WHITEBOXX")
        r = TD.degraded(g, "what is the coverage status?")
        res, _ = self.lab().call("explain_packet", {"claims": CX.specs(build_packet(r, "q"))})
        self.assertTrue(all(v["am_i_sure"] is False for v in res["explanations"].values()))   # UNVERIFIED stays so

    def test_c07_the_mapping_never_upgrades(self):
        from umbrella.lab import captain_explain as CX
        self.assertEqual([k for k, v in CX.FEDERATION_TO_CAPTAIN.items() if v == "OBSERVED_FACT"], ["OBSERVED"])
        self.assertFalse(any(v.startswith("FOUNDER_") for v in CX.FEDERATION_TO_CAPTAIN.values()))


if __name__ == "__main__":
    unittest.main()
