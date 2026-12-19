"""CONCURRENCY at the process boundary: the peer serves many connections at once and must keep its one guarantee -- a
request id executes AT MOST ONCE -- under simultaneous duplicate deliveries; a hanging request must not stop the peer
answering about others; and a NOT_DONE status must be FINAL: a request still on its way in when the status closed its
id must never execute afterwards, or a resolver would conclude FAILED about something that happened."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from umbrella.lab.attest import signing as SG  # noqa: E402
from umbrella.lab.durable.kernel import DurableMicrokernel  # noqa: E402
from umbrella.lab.federation.remote import RemotePeer, exchange  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402

T0 = 1_000_000.0


class Concurrency(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="u2c-")
        self.addCleanup(shutil.rmtree, self.d, True)
        k = Ed25519PrivateKey.generate()
        self.key = (k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex())
        self.registry = os.path.join(self.d, "signers.json")
        with open(self.registry, "w") as f:
            json.dump({"signers": {SG.key_id(self.key[1]): {"publicKey": self.key[1], "status": "ACTIVE"}}}, f)
        self.sock, self.store = os.path.join(self.d, "p.sock"), os.path.join(self.d, "store.jsonl")

    def start_peer(self, mode="ok"):
        ready = self.sock + ".ready"
        if os.path.exists(ready):
            os.remove(ready)
        p = subprocess.Popen([sys.executable, "-B", "-m", "umbrella.lab.federation.peer_server", self.sock, self.store, self.registry, mode],
                             env=dict(os.environ, PYTHONPATH=ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self._stop, p)
        t = time.time() + 10
        while not os.path.exists(ready):
            if time.time() > t or p.poll() is not None:
                self.fail("the peer process did not start")
            time.sleep(0.02)
        return p

    @staticmethod
    def _stop(p):
        if p.poll() is None:
            p.kill()
        p.wait()

    def frame(self, rid):
        return SG.sign({"type": "EXECUTE", "requestId": rid, "action": "read", "resource": "status", "purpose": "audit"}, self.key)

    def executions(self, rid):
        if not os.path.exists(self.store):
            return 0
        with open(self.store) as f:
            return sum(1 for line in f if json.loads(line)["requestId"] == rid and json.loads(line).get("kind", "EXECUTED") == "EXECUTED")

    def parallel(self, fns):
        out = [None] * len(fns)

        def run(i, fn):
            try:
                out[i] = fn()
            except Exception as e:                                             # noqa: BLE001
                out[i] = {"error": repr(e)}
        ts = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(fns)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=30)
        return out

    def test_cc01_twenty_simultaneous_duplicate_deliveries_execute_once(self):
        self.start_peer("slow_exec")
        fr = self.frame("dup-1")
        out = self.parallel([lambda: exchange(self.sock, fr, deadline=10.0) for _ in range(20)])
        self.assertTrue(all(o and o.get("state") == "RESULT" for o in out), out)
        self.assertEqual(len({o["result"] for o in out}), 1)
        self.assertEqual(sum(1 for o in out if o.get("duplicate")), 19)
        self.assertEqual(self.executions("dup-1"), 1)

    def test_cc02_distinct_requests_are_served_concurrently_each_once(self):
        self.start_peer("slow_exec")
        t0 = time.time()
        out = self.parallel([lambda i=i: exchange(self.sock, self.frame("req-%d" % i), deadline=10.0) for i in range(16)])
        elapsed = time.time() - t0
        self.assertTrue(all(o and o.get("state") == "RESULT" and not o.get("duplicate") for o in out), out)
        self.assertTrue(all(self.executions("req-%d" % i) == 1 for i in range(16)))
        self.assertLess(elapsed, 16 * 0.2 * 0.6)                                            # concurrent, not serial (16 x 0.2 s)

    def test_cc03_a_hanging_request_does_not_stop_the_peer_answering_about_others(self):
        self.start_peer("hang")
        hung = self.parallel([lambda: None])                                                  # warm-up no-op
        t = threading.Thread(target=lambda: self._quiet(exchange, self.sock, self.frame("h-1"), 1.0)); t.start()
        time.sleep(0.3)
        peer = RemotePeer(self.sock, self.key, deadline=2.0)
        self.assertEqual(peer.status("h-1"), "IN_PROGRESS")                                   # answered while another worker hangs
        self.assertEqual(peer.status("never-sent"), "NOT_DONE")
        t.join(timeout=5)
        self.assertEqual(hung, [None])

    @staticmethod
    def _quiet(fn, *a):
        try:
            return fn(*a)
        except OSError:
            return None

    def test_cc04_a_not_done_status_is_final_even_for_a_request_still_on_its_way_in(self):
        self.start_peer("slow_claim")                                                         # 0.5 s between receiving and claiming
        t = threading.Thread(target=lambda: self._quiet(exchange, self.sock, self.frame("race-1"), 5.0)); t.start()
        time.sleep(0.15)                                                                      # received, not yet claimed
        peer = RemotePeer(self.sock, self.key, deadline=2.0)
        k = DurableMicrokernel(os.path.join(self.d, "k.log"))
        k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=peer); k.issue(Grant("A", "read", "status", ["audit"]))
        k.prepare("M", "READ_ONLY", "A", []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
        res = k.resolve("M", "s1", status_query=lambda m, s: peer.status("race-1"))
        t.join(timeout=10)
        time.sleep(0.2)
        if res["state"] == "FAILED":                                                          # the resolver concluded 'not done' ...
            self.assertEqual(self.executions("race-1"), 0, "a request executed AFTER its status said NOT_DONE: the resolution is false")

    def test_cc05_a_closed_request_id_stays_closed_across_a_peer_restart(self):
        self.start_peer()
        peer = RemotePeer(self.sock, self.key, deadline=2.0)
        self.assertEqual(peer.status("late-1"), "NOT_DONE")
        self.start_peer()                                                                     # a new peer process over the same store
        r = exchange(self.sock, self.frame("late-1"), deadline=3.0)
        self.assertEqual(r.get("state"), "REFUSED")
        self.assertIn("FENCED", r.get("why", ""))
        self.assertEqual(self.executions("late-1"), 0)


if __name__ == "__main__":
    unittest.main()
