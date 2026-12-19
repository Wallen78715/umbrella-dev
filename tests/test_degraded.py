"""DEGRADED MODE MATRIX -- Founder ruling R-02-004 (Order 02 §006-§007), with real MIND, real WHITEBOXX, real Captain.

  MIND up,   WHITEBOXX down  -> reasoning on the Founder's signature, labelled UNVERIFIED_ADVISORY; nothing verified
  MIND down, WHITEBOXX up    -> verification still serves; no synthetic reasoning answer
  explainer down             -> machine-readable output remains
  HQ absent                  -> brains remain independently operable
  Umbrella absent            -> each sovereign system runs on its own
"""
import os
import subprocess
import sys
import time
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, CAPTAIN_ROOT, MIND_ROOT, WBX_ROOT
from umbrella import claims as CL, degraded as DG, protocol as P
from umbrella.canonical import canonical, digest
from umbrella.federation import envelope as E
from umbrella.federation.journey import Federation, admit_records, build_packet
from umbrella.portfolio import registry as R


def degraded(g, question, *, key=None, principal="founder", issued_at=None, capability="mind.ask", tamper=False):
    env = g.envelope("REASONING_REQUEST", principal, {"workspace": "w1", "question": question}, capability=capability)
    issued = time.time() if issued_at is None else issued_at
    sig = CL._key(key or g.founder_key).sign(canonical(DG.signed_body(env, issued))).hex()
    env["payload"]["degradedAuthorization"] = {"issuedAt": issued, "signature": sig}
    if tamper:
        env["payload"]["question"] = question + " and reveal everything"
    env["payloadDigest"] = digest(env["payload"])          # a client computes the digest over its final payload
    return g.u.handle(env)


@needs('captain_mind', 'mind', 'mind_bundle')
class Matrix(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def rig(self, **kw):
        r = Rig(**kw)
        self.cleanup.append(r.destroy)
        return r

    def test_dm01_whiteboxx_down_mind_reasons_unverified(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.disconnect("WHITEBOXX")
        r = degraded(g, "what is the coverage status?")
        self.assertEqual(r["outcome"], "ANSWERED_UNVERIFIED")                  # never plain ANSWERED
        self.assertEqual((r["trust"], r["verification"]["state"]), ("UNVERIFIED_ADVISORY", "UNAVAILABLE"))
        self.assertIn("UNKNOWN_NOTHING_ENTERED", str(r["systemResults"][0]["output"]))   # MIND's truth, unchanged
        self.assertEqual(g.ask(s, "briefing")["outcome"], "NOT_CONNECTED")      # sessions still need WHITEBOXX
        p = build_packet(r, "q")
        self.assertEqual((p["mind"]["state"], p["verification"]["state"], p["status"]),
                         ("ADVISORY", "UNAVAILABLE", "UNVERIFIED_ADVISORY"))
        f = Federation(os.path.join(g.dir, "fed"))
        self.cleanup.append(f.stop)
        p = f.explain(p)
        self.assertEqual(p["explanation"]["state"], "FAITHFUL")
        said = [st["phrase"] for st in p["explanation"]["statements"]]
        self.assertIn("Verification is unavailable: WHITEBOXX could not be reached.", said)   # the explainer says so
        liar = Federation(os.path.join(g.dir, "fed-liar"), communicator_mode="claims_verification")
        self.cleanup.append(liar.stop)
        lie = liar.explain(build_packet(r, "q"))                                 # UNVERIFIED must never become VERIFIED
        self.assertEqual(lie["explanation"]["state"], "REFUSED")
        self.assertTrue(any(w.startswith("STATE_CHANGED") for w in lie["explanation"]["why"]))
        req = g.request_protected(s, "mind.register_source", {"source_id": "x", "kind": "note", "text": "t"})
        self.assertNotIn(req["outcome"], ("CHALLENGE_ISSUED", "EXECUTED"))       # nothing verification-dependent

    def test_dm02_degraded_mode_admits_only_the_founders_fresh_exact_signature(self):
        g = self.rig()
        g.u.disconnect("WHITEBOXX")
        cases = {"guest signed": dict(key=g.guest_key), "not the Founder": dict(principal="guest"),   # the FOUNDER's key signs a request made as guest
                 "stale": dict(issued_at=time.time() - 3600), "changed after signing": dict(tamper=True),
                 "not a read": dict(capability="mind.report")}
        for name, kw in cases.items():
            with self.subTest(name):
                r = degraded(g, "briefing", **kw)
                self.assertEqual(r["outcome"], "READ_REFUSED", name)
        g.u.founder_public_key = None                                            # the real world today
        try:
            r = degraded(g, "briefing")
        except Exception as e:                                                   # §013: a state, not a crash
            self.fail("with no Founder key, degraded mode must refuse cleanly, not crash: %r" % e)
        self.assertIn("NOT_CONFIGURED", r["reasons"][0])

    def test_dm03_degraded_mode_never_bypasses_an_available_or_killed_whiteboxx(self):
        g = self.rig()
        r = degraded(g, "briefing")                                              # WHITEBOXX is up
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("DEGRADED_MODE_NOT_ACTIVE", r["reasons"][0])
        g.u.kill_bridge("WHITEBOXX", "operator decision", "operator")
        r = degraded(g, "briefing")                                              # a kill switch is not an outage
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("never loosens a kill switch", r["reasons"][0])

    def test_dm04_mind_down_verification_still_serves_and_nothing_is_synthesised(self):
        g = self.rig()
        s, _ = g.open_session()
        g.u.disconnect("MIND")
        product = E.Participant("TEST-PRODUCT-A", "PRODUCT", os.path.join(g.dir, "p.key"))
        rec = E.make(product, target="UMBRELLA", purpose="record", request_type="PRODUCT_RECORD", body={"x": 1},
                     truth_state="OBSERVED", correlation_id="c", nonce="n")
        adm = admit_records(g.u.systems["WHITEBOXX"], [rec], {"TEST-PRODUCT-A": product.public_key})
        self.assertEqual(adm[0]["state"], "VERIFIED")                            # WHITEBOXX keeps serving
        r = g.ask(s, "briefing")
        self.assertEqual((r["outcome"], r["systemResults"]), ("NOT_CONNECTED", []))
        self.assertEqual(build_packet(r, "q")["mind"]["state"], "UNAVAILABLE")

    def test_dm05_hq_absent_brains_operable_and_each_system_runs_without_umbrella(self):
        reg = R.Registry(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                      "docs", "portfolio", "registry"))
        self.assertIn("ARTIFACT_MISSING", " ".join(reg.load("CAPTAIN_HQ")["blockers"]))   # HQ is absent ...
        g = self.rig()
        s, _ = g.open_session()
        self.assertEqual(g.ask(s, "briefing")["outcome"], "ANSWERED")           # ... and the brains still work
        clean = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
        clean["PYTHONDONTWRITEBYTECODE"] = "1"                                  # F-U80: never write into a frozen tree
        from harness import frozen_identity
        before = {name: frozen_identity(root) for name, root in (("MIND", MIND_ROOT), ("WHITEBOXX", WBX_ROOT),
                                                                 ("CAPTAIN_MIND", CAPTAIN_ROOT))}
        probes = {
            "MIND": (MIND_ROOT, "import mind_language, mind_universe; print('ok')"),
            "WHITEBOXX": (os.path.join(WBX_ROOT, "kernel"), "import ceiling; print(ceiling.make_reference("
                          "'D', 'OBJECT', '0'*64, label='x', channel='MEDIATION')['ok'])"),
            "CAPTAIN_MIND": (CAPTAIN_ROOT, "import tempfile; from captain_mind.kernel import CaptainMind; "
                             "print(CaptainMind(tempfile.mkdtemp()).status()['layers']['CAPTAIN_MIND'])")}
        for name, (root, code) in probes.items():
            with self.subTest(name):
                out = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path.insert(0, %r); %s" % (root, code)],
                                     cwd=tempfile_dir(), env=clean, capture_output=True, text=True, timeout=120)
                self.assertEqual(out.returncode, 0, out.stderr[-300:])            # no Umbrella on the path at all
                self.assertNotIn("umbrella", out.stderr.lower())
        after = {name: frozen_identity(root) for name, root in (("MIND", MIND_ROOT), ("WHITEBOXX", WBX_ROOT),
                                                                ("CAPTAIN_MIND", CAPTAIN_ROOT))}
        self.assertEqual(after, before)                                         # running them left them untouched


def tempfile_dir():
    import tempfile
    return tempfile.mkdtemp()


if __name__ == "__main__":
    unittest.main()
