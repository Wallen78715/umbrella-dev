"""FAILURE ISOLATION: three consecutive peer failures open that peer's circuit; open means refused WITHOUT calling;
other peers are unaffected; after the cooldown exactly one non-consequential probe validates the peer; a consequential
step is never the probe; authority refusals never count; nothing is retried."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402
from umbrella.lab.microkernel.kernel import Microkernel  # noqa: E402

T0 = 1_000_000.0


class Flaky:
    def __init__(self, fail=True):
        self.calls, self.fail = 0, fail

    def __call__(self, action, resource, purpose):
        self.calls += 1
        if self.fail:
            raise RuntimeError("down")
        return {"result": "ok", "sideEffects": "PRODUCT_STATE" if action == "write" else "NONE"}


class BreakerTests(unittest.TestCase):
    def setUp(self):
        self.k = Microkernel(); self.k.register_identity("A", "pk")
        self.bad, self.good = Flaky(), Flaky(fail=False)
        self.k.register_identity("BAD", "pk", handler=self.bad); self.k.register_identity("GOOD", "pk", handler=self.good)
        for r in ("bad.status", "good.status"):
            self.k.authority.issue(Grant("A", "read", r, ["audit"]))
        self.k.authority.issue(Grant("A", "write", "bad.log", ["audit"], side_effects="PRODUCT_STATE"))
        self.k.prepare("M", "STATE_CHANGING", "A", []); self.k.transition("M", "AUTHORIZED"); self.k.transition("M", "RUNNING")
        self.n = 0

    def ask(self, peer, resource, now=T0, action="read", purpose="audit"):
        self.n += 1
        return self.k.route("M", {"id": "s%d" % self.n, "who": "A", "action": action, "resource": resource, "purpose": purpose, "peer": peer}, now=now)

    def open_bad(self):
        for _ in range(3):
            self.assertEqual(self.ask("BAD", "bad.status")["state"], "FAILED")

    def test_bk01_three_failures_open_the_circuit_and_open_means_not_called(self):
        self.open_bad()
        r = self.ask("BAD", "bad.status")
        self.assertTrue(r["why"].startswith("CIRCUIT_OPEN"))
        self.assertEqual(self.bad.calls, 3)

    def test_bk02_isolation_is_per_peer(self):
        self.open_bad()
        self.assertEqual(self.ask("GOOD", "good.status")["state"], "RESULT")

    def test_bk03_one_probe_after_the_cooldown_closes_or_reopens(self):
        self.open_bad()
        self.assertTrue(self.ask("BAD", "bad.status", now=T0 + 10)["why"].startswith("CIRCUIT_OPEN"))
        self.assertEqual(self.ask("BAD", "bad.status", now=T0 + 31)["state"], "FAILED")          # the probe fails ...
        self.assertTrue(self.ask("BAD", "bad.status", now=T0 + 32)["why"].startswith("CIRCUIT_OPEN"))   # ... and the circuit reopens
        self.assertEqual(self.bad.calls, 4)
        self.bad.fail = False
        self.assertEqual(self.ask("BAD", "bad.status", now=T0 + 62)["state"], "RESULT")          # a later probe succeeds: closed
        self.assertEqual(self.ask("BAD", "bad.status", now=T0 + 62)["state"], "RESULT")

    def test_bk04_a_consequential_step_is_never_the_probe_and_nothing_is_retried(self):
        self.open_bad()
        r = self.ask("BAD", "bad.log", now=T0 + 31, action="write")
        self.assertTrue(r["why"].startswith("CIRCUIT_HALF_OPEN"))
        self.assertEqual(self.bad.calls, 3)                                                          # the write never reached the peer

    def test_bk05_authority_refusals_never_count(self):
        for _ in range(5):
            self.assertTrue(self.ask("BAD", "bad.status", purpose="export")["why"].startswith("AUTHORITY_DENIED"))
        self.assertEqual(self.k.breakers.get("BAD").state if "BAD" in self.k.breakers else "CLOSED", "CLOSED")
        self.assertEqual(self.bad.calls, 0)


if __name__ == "__main__":
    unittest.main()
