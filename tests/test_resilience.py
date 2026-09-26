"""TRACK 2 PHASE 7: circuit breakers that say why, a single half-open probe, bounded in-flight work, per-peer isolation."""
import threading
import time
import unittest

import harness  # noqa: F401
from umbrella.core import authority as A, control as C, kernel as K, peers as P

G = [{"principal": "UMBRELLA", "action": "ask", "target": t, "capability": "c", "purpose": "p"} for t in ("A", "B")]
_n = [0]


def env(target, at, timeout_ms=2000):
    _n[0] += 1
    return {"requestId": "RR%d" % _n[0], "traceId": "T", "correlationId": "C", "parentRequest": None, "sourceSystem": "UMBRELLA",
            "targetSystem": target, "sourceInstance": "u", "targetCapability": "c", "principal": "FOUNDER", "purpose": "p",
            "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1", "createdAt": at, "expiresAt": at + 600,
            "freshnessCeiling": 600.0, "nonce": "RN%d" % _n[0], "replayToken": "r", "authorityCeiling": "ADVISORY",
            "truthSemantics": "PRESERVE", "provenance": [], "sensitivity": "INTERNAL", "expectedResponse": "x",
            "timeoutMs": timeout_ms, "cancellation": "NOT_CANCELLABLE", "idempotencyKey": None, "payload": {}}


class Resilience(unittest.TestCase):
    def kernel(self, **kw):
        k = K.Kernel(A.Authority(G), **kw)
        self.a, self.b = P.Peer("A", "PRODUCT", "c", behaviour="crash"), P.Peer("B", "PRODUCT", "c")
        k.register(self.a); k.register(self.b)
        return k

    def test_rs01_a_breaker_opens_and_says_why(self):
        k, t = self.kernel(failure_threshold=3, cooldown=10.0), time.time()
        for _ in range(3):
            self.assertEqual(k.route(env("A", t), now=t)["state"], "UNAVAILABLE")
        r = k.route(env("A", t), now=t)
        self.assertTrue(str(r["refusalReason"]).startswith("CIRCUIT_OPEN"), r)
        self.assertIn("PEER_CRASHED", r["refusalReason"])                         # §031: the cause stays visible
        self.assertEqual(self.a.calls, 3)                                        # refused without touching the peer
        self.assertEqual(C.health(k)["A"]["circuit"], "OPEN")

    def test_rs02_after_cooldown_exactly_one_probe(self):
        k, t = self.kernel(failure_threshold=1, cooldown=10.0), time.time()
        k.route(env("A", t), now=t)                                              # opens
        self.a.behaviour, self.a.hang_s = "hang", 0.5
        later = t + 11
        results = {}
        probe = threading.Thread(target=lambda: results.setdefault("probe", k.route(env("A", later), now=later)))
        probe.start(); time.sleep(0.1)
        second = k.route(env("A", later), now=later)                             # while the probe is in flight
        probe.join()
        self.assertTrue(str(second["refusalReason"]).startswith("CIRCUIT_HALF_OPEN"), second)   # a failure, never a crash
        self.assertEqual(results["probe"]["state"], "RESULT")                    # the probe answered: closed again
        self.assertEqual(getattr(k.breakers.get("A"), "state", None), "CLOSED")

    def test_rs03_hung_calls_saturate_and_are_refused_not_multiplied(self):
        k, t = self.kernel(failure_threshold=5, max_inflight=2), time.time()
        self.a.behaviour, self.a.hang_s = "hang", 0.5
        for _ in range(2):
            self.assertEqual(k.route(env("A", t, timeout_ms=50), now=t)["state"], "TIMEOUT_OUTCOME_UNKNOWN")
        r = k.route(env("A", t, timeout_ms=50), now=t)
        self.assertTrue(str(r["refusalReason"]).startswith("BACKPRESSURE"), r)
        self.assertEqual(self.a.calls, 2)                                        # no third thread was started
        time.sleep(0.6)                                                           # the hung calls truly return
        self.a.behaviour = "ok"
        self.assertEqual(k.route(env("A", t), now=t)["state"], "RESULT")

    def test_rs04_one_peers_breaker_never_touches_another(self):
        k, t = self.kernel(failure_threshold=1), time.time()
        k.route(env("A", t), now=t)
        self.assertEqual(getattr(k.breakers.get("A"), "state", None), "OPEN")
        self.assertEqual(k.route(env("B", t), now=t)["state"], "RESULT")


if __name__ == "__main__":
    unittest.main()
