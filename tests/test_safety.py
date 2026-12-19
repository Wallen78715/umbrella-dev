"""SAFETY CONTROLS: kill switches (tighten fast, loosen only by signed decision), incident mode (stop when evidence or a
frozen system can no longer be trusted), a circuit breaker, and serialization integrity (§038, §048, §087, §088)."""
import json
import os
import signal
import subprocess
import tempfile
import time
import unicodedata
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1

from harness import Rig, F, P
from umbrella import claims as CL
from umbrella.canonical import canonical, digest
from umbrella.federation import envelope as E
from umbrella.mesh.core_client import CoreClient, CoreUnavailable


def signed(key_path, scope, decision_id=None):
    d = {"decisionId": decision_id or ("DEC-" + os.urandom(5).hex()), "authority": "FOUNDER", "decision": "approve",
         "scope": scope, "issuedAt": time.time(), "expiresAt": time.time() + 120, "reversibility": "REVERSIBLE",
         "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
    return {"decision": d, "signature": CL._key(key_path).sign(canonical(d)).hex()}


@needs('captain_mind', 'mind', 'mind_bundle')
class Safety(unittest.TestCase):
    def setUp(self):
        self.cleanup = []

    def tearDown(self):
        for c in reversed(self.cleanup):
            c()

    def rig(self, **kw):
        r = Rig(**kw)
        self.cleanup.append(r.destroy)
        return r

    def test_s01_kill_switch_tightens_fast_and_loosens_only_by_decision(self):
        g = self.rig()
        s, _ = g.open_session()
        self.assertEqual(g.ask(s, "briefing")["outcome"], "ANSWERED")
        pub = g.principals["founder"]["publicKey"]
        g.u.kill_bridge("MIND", "suspected misbehaviour", "operator")
        self.assertEqual(g.ask(s, "briefing")["outcome"], "NOT_CONNECTED")
        self.assertTrue(os.path.isdir(os.path.join(g.state_dir, "mind-runtime")))    # MIND's state is kept
        self.assertEqual(g.u.connect("MIND")["state"], "KILLED")                     # no quiet reconnect
        with self.assertRaises(PermissionError):
            g.u.restore_bridge("MIND", None, pub)
        with self.assertRaises(PermissionError):
            g.u.restore_bridge("MIND", signed(g.founder_key, {"restoreBridge": "WHITEBOXX"}), pub)
        with self.assertRaises(PermissionError):
            g.u.restore_bridge("MIND", signed(g.guest_key, {"restoreBridge": "MIND"}), pub)
        ok = signed(g.founder_key, {"restoreBridge": "MIND"})
        self.assertEqual(g.u.restore_bridge("MIND", ok, pub)["state"], "CONNECTED")
        self.assertEqual(g.ask(s, "briefing")["outcome"], "ANSWERED")
        g.u.kill_bridge("MIND", "again", "operator")
        with self.assertRaises(PermissionError):
            g.u.restore_bridge("MIND", ok, pub)                                      # a decision is used once

    def test_s02_tampered_evidence_opens_an_incident(self):
        g = self.rig()
        s, _ = g.open_session()
        g.ask(s, "briefing")
        self.assertEqual(g.u.check_integrity(), [])
        with open(g.u.ledger.path) as f:
            lines = f.read().splitlines()
        with open(g.u.ledger.path, "w") as f:
            f.write("\n".join(lines[:-1]) + "\n")                                   # the last event vanishes on disk
        problems = g.u.check_integrity()
        self.assertTrue(problems and "differs from the chain in memory" in problems[0])
        r = g.ask(s, "briefing")
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("INCIDENT_MODE", r["reasons"][0])
        self.assertEqual(g.send("HEALTH_REQUEST", "founder", {})["outcome"], "HEALTH")   # health still answers
        pub = g.principals["founder"]["publicKey"]
        with self.assertRaises(PermissionError):
            g.u.resolve_incident(None, pub)
        inc = g.u.incident["incidentId"]
        self.assertEqual(g.u.resolve_incident(signed(g.founder_key, {"resolveIncident": inc}), pub)["incidentId"], inc)

    def test_s03_a_drifted_frozen_system_opens_an_incident(self):
        copy = tempfile.mkdtemp(prefix="mind-copy-")
        import shutil
        self.cleanup.append(lambda: shutil.rmtree(copy, ignore_errors=True))     # F-U89
        subprocess.run(["git", "clone", "-q", __import__("umbrella.paths", fromlist=["x"]).mind_bundle()
                        if not os.environ.get("UMBRELLA_MIND_BUNDLE") else os.environ["UMBRELLA_MIND_BUNDLE"],
                        copy + "/m"], check=True, capture_output=True)
        subprocess.run(["git", "-c", "advice.detachedHead=false", "checkout", "-q",
                        "47f41a40c42bcfad96d158ea300e31cd4d3d77d2"], cwd=copy + "/m", check=True, capture_output=True)
        g = self.rig(mind_root=copy + "/m")                                         # a disposable copy, never the real one
        s, _ = g.open_session()
        self.assertEqual(g.u.check_integrity(), [])
        with open(os.path.join(copy, "m", "README.md"), "a") as f:
            f.write("\nsomeone was here\n")
        problems = g.u.check_integrity()
        self.assertIn("MIND frozen checkout has modified tracked files", problems)
        self.assertEqual(g.ask(s, "briefing")["outcome"], "REFUSED")

    def test_s04_circuit_breaker_stops_hammering_a_stalled_core(self):
        d = tempfile.mkdtemp()
        pub = F.generate_keypair(os.path.join(d, "f.key"))
        c = CoreClient(os.path.join(d, "core"), pub, timeout=1.0, cooldown=2.0)
        self.cleanup.append(c.stop)
        os.kill(c.pid, signal.SIGSTOP)
        try:
            with self.assertRaises(CoreUnavailable):
                c.status()                                                          # times out once
            t = time.monotonic()
            with self.assertRaises(CoreUnavailable) as e:
                c.status()                                                          # then fails fast, untouched
            self.assertLess(time.monotonic() - t, 0.3)
            self.assertIn("CIRCUIT_OPEN", str(e.exception))
        finally:
            os.kill(c.pid, signal.SIGCONT)
        time.sleep(2.3)
        self.assertEqual(c.status()["state"], "CORE_ONLINE")                        # half-open probe succeeds

    def test_s05_serialization_integrity(self):
        a = json.loads('{"b": 1, "a": [1, 2], "c": {"y": 1, "x": 2}}')
        b = json.loads('{ "c" : { "x":2 , "y":1 } , "a":[1,2] , "b":1 }')
        self.assertEqual(canonical(a), canonical(b))                                # order and whitespace irrelevant
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad), self.assertRaises(ValueError):
                canonical({"x": bad})                                               # not JSON: refused, not encoded
        self.assertEqual(len({digest(v) for v in (1, 1.0, True, "1", None)}), 5)   # no type confusion
        nfc, nfd = unicodedata.normalize("NFC", "é"), unicodedata.normalize("NFD", "é")
        self.assertNotEqual(digest(nfc), digest(nfd))                               # different bytes, different claims
        d = tempfile.mkdtemp()
        mind = E.Participant("MIND-ADAPTER", "MIND", os.path.join(d, "m.key"))
        inbox = E.Recipient("UMBRELLA", {"MIND-ADAPTER": {"role": "MIND", "publicKey": mind.public_key}}, d)
        env = E.make(mind, target="UMBRELLA", purpose="t", request_type="R", body={}, truth_state="ADVISORY",
                     correlation_id="c", nonce="n1")
        text = json.dumps(env)
        smuggled = text[:-1] + ', "truthState": "OBSERVED"}'                         # a duplicate key, last one wins
        self.assertEqual(inbox.accept(json.loads(smuggled))[0], ["FAILED_INTEGRITY"])


if __name__ == "__main__":
    unittest.main()
