"""TRACK 2 §016-§019: the REAL frozen triad through the kernel -- MIND verbatim and never promoted, WHITEBOXX's verdict
with its scope, Captain read-only; degraded verification presented as exactly that."""
import json
import shutil
import tempfile
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, CAPTAIN_ROOT
from umbrella import claims as CL
from umbrella.core import authority as A, evidence as V, kernel as K, orchestra as O, presentation as PR, triad as T
from umbrella.federation.captain import CaptainMindAdapter
from test_kernel import env

G = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": c, "purpose": "review"}
     for t, c in (("MIND", "mind.ask"), ("WHITEBOXX", "verify.claim"), ("CAPTAIN", "captain.status"))]
Q = "what is the coverage status?"


@needs('captain_mind', 'mind', 'mind_bundle')
class Triad(unittest.TestCase):
    """The claim's exact WHITEBOXX semantics were learned from the real system (D-T2-016), not assumed."""
    @classmethod
    def setUpClass(cls):
        cls.g = Rig()
        cls.k = K.Kernel(A.Authority(G))
        cls.mind, cls.wbx = T.MindPeer(cls.g.u.systems["MIND"]), T.WhiteboxPeer(cls.g.u.systems["WHITEBOXX"])
        cls.k.register(cls.mind); cls.k.register(cls.wbx)

    @classmethod
    def tearDownClass(cls):
        cls.g.destroy()

    def ask(self, question):
        return self.k.route(env(target="MIND", capability="mind.ask", payload={"question": question}))

    def test_tr01_mind_travels_verbatim_and_is_never_promoted(self):
        direct, _ = self.g.u.systems["MIND"].ask(Q)
        r = self.ask(Q)
        self.assertEqual((r["state"], r["truthState"]), ("RESULT", "ASSERTED_BY_MIND"))       # §017: MIND's assertion
        self.assertEqual(r["result"]["output"], direct["output"])                                 # verbatim
        self.assertEqual(json.dumps(r["result"]).count("UNKNOWN"), json.dumps(direct).count("UNKNOWN"))
        self.assertIs(r["result"]["output"]["provenance"]["model_involved_in_facts"], False)
        self.assertEqual(self.mind.identity["label"], T.REAL)
        odd = self.ask("zzqx vorp blen?")
        self.assertEqual((odd["state"], odd["result"]), ("UNKNOWN", None))                        # not understood

    def test_tr02_whiteboxx_keeps_its_scope(self):
        r = self.ask(Q)
        sr = dict(r["result"], resultDigest=r["evidenceRefs"][0].split(":", 1)[1])            # as the proven path builds it
        claim = CL.make_claim(sr, correlation_id="T2-TRIAD", principal="founder", valid_for=60,
                              key_path=self.g.u._bridge_key, asserted_at=time.time())
        v = self.k.route(env(target="WHITEBOXX", capability="verify.claim", payload={"claim": claim}))
        self.assertEqual((v["state"], v["truthState"]), ("RESULT", "PROVENANCE_AND_CURRENTNESS_ADJUDICATED"))
        self.assertIs(v["result"]["verified"], False)                                           # WHITEBOXX's own design
        self.assertIsNone(v["result"]["isTrue"])                                                 # §018: never truth
        self.assertIn(T.WBX_SCOPE, v["warnings"])
        ev = {"evidenceId": "EV-WBX", "source": "WHITEBOXX", "type": "VERDICT", "sha256": "0" * 64, "generatedAt": time.time(),
              "subject": "claim T2-TRIAD", "scope": ["claim.provenance", "claim.currentness"], "validFor": 60, "chain": [],
              "verifier": "WHITEBOXX", "location": "kernel trace", "historical": False}
        why = V.use_as(ev, "claim.truth", time.time())
        self.assertTrue(why and why[0].startswith("SCOPE_EXCEEDED"), why)
        forged = json.loads(json.dumps(claim))

        def tamper(o):                                                  # change the signed digest wherever it lives
            if isinstance(o, dict):
                if "resultDigest" in o:
                    o["resultDigest"] = "f" * 64
                    return True
                return any(tamper(v) for v in o.values())
            return False
        self.assertTrue(tamper(forged))                                  # a forgery that forges nothing proves nothing
        self.assertNotEqual(forged, claim)
        bad = self.k.route(env(target="WHITEBOXX", capability="verify.claim", payload={"claim": forged}))
        self.assertNotEqual(bad["truthState"], "PROVENANCE_AND_CURRENTNESS_ADJUDICATED")       # a forgery is never adjudicated

    def test_tr03_without_whiteboxx_nothing_is_presented_as_verified(self):
        r = self.ask(Q)
        k2 = K.Kernel(A.Authority(G))
        k2.register(T.MindPeer(self.g.u.systems["MIND"]))                                    # WHITEBOXX not connected
        v = k2.route(env(target="WHITEBOXX", capability="verify.claim", payload={"claim": {}}))
        self.assertEqual(v["state"], "UNAVAILABLE")
        packet = O.combine([{"system": "MIND", "role": "REASONER", "state": r["state"], "claim": "coverage",
                             "result": r["result"]["output"]["intent"], "provenance": r["provenance"]},
                            {"system": "WHITEBOXX", "role": "VERIFIER", "state": v["state"], "claim": "coverage",
                             "result": None, "provenance": []}])
        self.assertIn("VERIFICATION_UNAVAILABLE", packet["degraded"])
        self.assertEqual(PR.check(packet, PR.present(packet)), [])                              # what may be said
        why = PR.check(packet, "Everything is secure.")                                          # §019
        self.assertIn("DEGRADATION_NOT_STATED: VERIFICATION_UNAVAILABLE", why)
        self.assertTrue(any(w.startswith("UNSUPPORTED_ABSOLUTE") for w in why))

    def test_tr04_captain_is_connected_read_only_and_says_so(self):
        d = tempfile.mkdtemp(prefix="captain-state-")
        self.addCleanup(shutil.rmtree, d, True)
        cap = CaptainMindAdapter(CAPTAIN_ROOT, d)
        cap.connect()
        self.addCleanup(cap.disconnect)
        k3 = K.Kernel(A.Authority(G))
        k3.register(T.CaptainPeer(cap))
        r = k3.route(env(target="CAPTAIN", capability="captain.status"))
        self.assertEqual((r["state"], r["truthState"]), ("RESULT", "ASSERTED_BY_CAPTAIN"))
        self.assertIn("NOT_CONNECTED", json.dumps(r["result"]["communication"]))              # Captain's own truth


if __name__ == "__main__":
    unittest.main()
