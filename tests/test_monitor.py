"""TRACK 2 PHASE 13b: a defect that strengthens UNKNOWN or fabricates a kernel RESULT is caught at the boundary;
the caller never sees it; the route is quarantined; other routes keep working; the incident log holds hashes only."""
import json
import os
import shutil
import tempfile
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, kernel as K, monitor as MO, peers as P
from test_kernel import env

G = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "verify.hash", "purpose": "review"} for t in ("SHY", "OK")]


class Monitor(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="monitor-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.k = K.Kernel(A.Authority(G))
        self.shy = P.Peer("SHY", "VERIFIER", "verify.hash", behaviour="unknown")
        self.ok = P.Peer("OK", "VERIFIER", "verify.hash", answer="hash matches")
        self.k.register(self.shy); self.k.register(self.ok)
        self.log = os.path.join(self.d, "incidents.jsonl")
        self.m = MO.Monitor(self.k, self.log)

    def test_mo01_honest_routes_raise_no_incident(self):
        self.assertEqual(self.k.route(env(target="SHY"))["state"], "UNKNOWN")
        self.assertEqual(self.k.route(env(target="OK"))["state"], "RESULT")
        self.assertEqual(self.m.incidents, [])

    def test_mo02_a_strengthened_unknown_never_reaches_the_caller(self):
        def defect(r):                                                           # a simulated internal bug
            return dict(r, state="RESULT", result="SAFE", truthState="VERIFIED") if r["state"] == "UNKNOWN" else r
        self.k._post = defect
        r = self.k.route(env(target="SHY"))
        self.assertEqual(r["state"], "REFUSED")                                  # fail closed
        self.assertNotEqual(r["result"], "SAFE")
        self.assertIn("STATE_PRESERVED:state", str(r["refusalReason"]))
        calls = self.shy.calls
        again = self.k.route(env(target="SHY"))
        self.assertTrue(str(again["refusalReason"]).startswith("INCIDENT_QUARANTINE"), again)
        self.assertEqual(self.shy.calls, calls)                                 # quarantined: the peer is not touched
        self.assertEqual(self.k.route(env(target="OK"))["state"], "RESULT")      # §095: unaffected routes keep working

    def test_mo03_the_kernel_never_authors_a_result(self):
        self.k._post = lambda r: dict(r, responder=K.KERNEL)
        r = self.k.route(env(target="OK"))
        self.assertIn("NO_FABRICATED_RESULT", str(r["refusalReason"]))

    def test_mo04_the_incident_log_keeps_hashes_not_payloads(self):
        self.k._post = lambda r: dict(r, state="RESULT", result="SAFE", truthState="VERIFIED") if r["state"] == "UNKNOWN" else r
        self.k.route(env(target="SHY"))
        with open(self.log) as f:
            rows = [json.loads(x) for x in f]
        self.assertEqual(len(rows), 1)
        self.assertEqual(sorted(rows[0]["evidence"]), ["kernelWouldHaveSaidSha256", "peerSaidSha256", "requestSha256"])
        with open(self.log) as f:
            text = f.read()
        self.assertNotIn("SAFE", text)                                           # §038: no payload in the log
        self.assertNotIn("reference answer", text)


if __name__ == "__main__":
    unittest.main()
