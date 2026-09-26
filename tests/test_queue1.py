"""TRACK 2 QUEUE: sensitivity-aware routing (§042), the serving version recorded at dispatch across a hot swap (§066),
atomic replay-log compaction that never drops a live key (§024)."""
import os
import shutil
import tempfile
import threading
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, envelope as E, kernel as K, onboarding as O, peers as P
from test_kernel import env


class Queue1(unittest.TestCase):
    def kernel(self, *peers):
        g = [{"principal": "UMBRELLA", "action": "ask", "target": p.identity["systemId"], "capability": c, "purpose": "review"}
             for p in peers for c in p.capabilities]
        k = K.Kernel(A.Authority(g))
        for p in peers:
            k.register(p)
        return k

    def test_q101_nothing_goes_above_a_peers_declared_sensitivity(self):
        inner = P.Peer("INNER", "PRODUCT", "c")                                       # handles INTERNAL
        vault = P.Peer("VAULT", "PRODUCT", "c"); vault.identity["maxSensitivity"] = "SENSITIVE"
        k = self.kernel(inner, vault)
        r = k.route(env(target="INNER", capability="c", sensitivity="SENSITIVE"))
        self.assertTrue(str(r["refusalReason"]).startswith("SENSITIVITY_EXCEEDS_PEER"), r)
        self.assertEqual(inner.calls, 0)                                              # refused before the peer
        self.assertEqual(k.route(env(target="VAULT", capability="c", sensitivity="SENSITIVE"))["state"], "RESULT")
        self.assertEqual(k.route(env(target="INNER", capability="c", sensitivity="PUBLIC"))["state"], "RESULT")
        d = {"systemId": "INNER", "artifact": "reference-peer-1.0", "adapter": "umbrella.core.peers", "role": "PRODUCT",
             "capabilities": [{"name": "c", "version": "1", "states": ["RESULT"]}], "schema": "2.0", "truthSemantics": "PRESERVE",
             "authorityCeiling": "ADVISORY", "provenance": "p", "privacy": "SENSITIVE", "degradedBehaviour": "d", "recovery": "r", "tests": "t"}
        self.assertTrue(any("privacy declared" in f for f in O.conformance(inner, d)["findings"]))   # a claim the system cannot back

    def test_q102_the_version_that_served_is_captured_at_dispatch(self):
        v1 = P.Peer("SWAP", "PRODUCT", "c", behaviour="hang", hang_s=0.3)
        k = self.kernel(v1)
        first = env(target="SWAP", capability="c", timeout_ms=2000)
        t = threading.Thread(target=lambda: k.route(first)); t.start()
        time.sleep(0.1)
        v2 = P.Peer("SWAP", "PRODUCT", "c"); v2.identity["artifact"] = "reference-peer-2.0"
        d = {"systemId": "SWAP", "artifact": "reference-peer-2.0", "adapter": "umbrella.core.peers", "role": "PRODUCT",
             "capabilities": [{"name": "c", "version": "1", "states": ["RESULT"]}], "schema": "2.0", "truthSemantics": "PRESERVE",
             "authorityCeiling": "ADVISORY", "provenance": "p", "privacy": "INTERNAL", "degradedBehaviour": "d", "recovery": "r", "tests": "t"}
        O.replace(k, "SWAP", v2, d, O.conformance(v2, d))                                # while the first call is in flight
        second = env(target="SWAP", capability="c")
        k.route(second)
        t.join()
        served = {x["requestId"]: x.get("servedBy") for x in k.trace if x["state"] == "RESULT"}
        self.assertEqual(served[first["requestId"]], "SWAP@reference-peer-1.0")        # never re-attributed to v2
        self.assertEqual(served[second["requestId"]], "SWAP@reference-peer-2.0")

    def test_q103_compaction_keeps_every_live_key_and_survives_a_crash(self):
        d = tempfile.mkdtemp(prefix="compact-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "replay.log")
        g = E.DurableReplayGuard(path)
        now = time.time()
        old = [env(target="X"), env(target="X")]
        for e in old:
            e["createdAt"], e["expiresAt"] = now - 100, now - 50
            g.check_and_record(e, now - 60)                                            # recorded while still valid
        live = env(target="X")
        E.validate_request(live, g)
        with self.assertRaises(OSError):
            E.compact(g, now, _crash_before_rename=True)
        with open(path) as f:
            self.assertEqual(sum(1 for _ in f), 6)                                     # the old log, whole
        self.assertEqual(E.compact(g, now), {"kept": 2})                               # the live nonce and request id
        restarted = E.DurableReplayGuard(path)
        self.assertEqual(E.validate_request(dict(live), restarted), ["REPLAY_NONCE"])  # the live window survived


if __name__ == "__main__":
    unittest.main()
