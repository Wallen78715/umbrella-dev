"""TWO-PROCESS FEDERATION: the peer runs in its own OS process behind a local socket. A round trip records evidence;
'nothing was sent' is a failure while 'sent, then no reply' is an UNKNOWN outcome; a peer that acted and died is
resolved by its persisted, idempotent status -- never by re-execution; a hanging peer ends with a human; an unreachable
peer is isolated by the breaker; unsigned, stranger-signed and altered requests are refused by the peer; a duplicate
delivery executes once; a KERNEL PROCESS that dies mid-mission is restored in another process and resolved by status.
RECOVERS: umbrella/lab/federation/remote.py, umbrella/lab/federation/peer_server.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
from umbrella.lab.microkernel.kernel import Microkernel  # noqa: E402

T0 = 1_000_000.0
STEP = {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}
DRIVER = r"""
import os, sys
sys.path.insert(0, sys.argv[4])
from umbrella.lab.attest import signing as SG
from umbrella.lab.durable.kernel import Crash, DurableMicrokernel
from umbrella.lab.federation.remote import RemotePeer
from umbrella.lab.microkernel.calculus import Grant
log, sock, keyfile = sys.argv[1:4]
k = DurableMicrokernel(log)
k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=RemotePeer(sock, SG.load_private(keyfile)))
k.issue(Grant("A", "read", "status", ["audit"]))
k.prepare("M", "READ_ONLY", "A", []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
k.crash_at = "AFTER_EXECUTION_BEFORE_ACK"
try:
    k.route("M", {"id": "s1", "who": "A", "action": "read", "resource": "status", "purpose": "audit", "peer": "P"}, now=1000000.0)
except Crash:
    os._exit(137)                       # the KERNEL PROCESS dies here: nothing after the log's last fsync survives
os._exit(0)
"""


def keypair():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class TwoProcess(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="u2p-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.key = keypair()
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
        deadline = time.time() + 10
        while not os.path.exists(ready):
            if time.time() > deadline or p.poll() is not None:
                self.fail("the peer process did not start")
            time.sleep(0.02)
        return p

    @staticmethod
    def _stop(p):
        if p.poll() is None:
            p.kill()
        p.wait()

    def executions(self, rid):
        if not os.path.exists(self.store):
            return 0
        with open(self.store) as f:
            return sum(1 for line in f if json.loads(line)["requestId"] == rid and json.loads(line).get("kind", "EXECUTED") == "EXECUTED")

    def kernel(self, peer, durable=False):
        k = DurableMicrokernel(os.path.join(self.d, "kernel.log")) if durable else Microkernel()
        k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=peer)
        (k.issue if durable else k.authority.issue)(Grant("A", "read", "status", ["audit"]))
        k.prepare("M", "READ_ONLY", "A", []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
        return k

    def test_tp01_a_round_trip_across_a_process_boundary(self):
        proc = self.start_peer()
        k = self.kernel(RemotePeer(self.sock, self.key))
        r = k.route("M", STEP, now=T0)
        self.assertEqual((r["state"], r["result"]), ("RESULT", "read status for audit"))
        self.assertTrue(k.evidence_ok(r["evidence"]))
        self.assertEqual(self.executions("M:s1"), 1)
        self.assertNotEqual(proc.pid, os.getpid())

    def test_tp02_a_peer_that_acted_and_died_is_unknown_then_resolved_by_its_status(self):
        dying = self.start_peer("die_after_execute")
        peer = RemotePeer(self.sock, self.key)
        k = self.kernel(peer, durable=True)
        r = k.route("M", STEP, now=T0)
        self.assertEqual(r["state"], "OUTCOME_UNKNOWN")                                  # sent, no reply: never FAILED, never RESULT
        self.assertEqual(dying.wait(timeout=10), 9)
        self.assertEqual(self.executions("M:s1"), 1)                                      # it DID act
        self.start_peer("ok")                                                             # a new peer process over the same store
        res = k.resolve("M", "s1", status_query=lambda m, s: peer.status("%s:%s" % (m, s)))
        self.assertEqual((res["resolution"], res["state"]), ("STATUS_QUERY", "SUCCEEDED"))
        self.assertEqual(self.executions("M:s1"), 1)                                      # resolved without re-execution

    def test_tp03_nothing_sent_is_a_failure_and_the_breaker_isolates_an_unreachable_peer(self):
        peer = RemotePeer(os.path.join(self.d, "nobody.sock"), self.key)
        k = self.kernel(peer)
        for i in range(3):
            r = k.route("M", dict(STEP, id="s%d" % i), now=T0)
            self.assertEqual(r["state"], "FAILED")
            self.assertIn("nothing was sent", r["why"])
        r = k.route("M", dict(STEP, id="s9"), now=T0)
        self.assertTrue(r["why"].startswith("CIRCUIT_OPEN"))
        self.assertEqual(peer.connects, 3)                                               # the fourth attempt never touched the socket

    def test_tp04_the_peer_refuses_unverifiable_requests_and_the_kernel_never_records_them_as_results(self):
        self.start_peer()
        body = {"type": "EXECUTE", "requestId": "X:1", "action": "read", "resource": "status", "purpose": "audit"}
        self.assertEqual(exchange(self.sock, body).get("why"), "REQUEST_UNSIGNED")
        self.assertTrue(exchange(self.sock, SG.sign(body, keypair())).get("why", "").startswith("REQUEST_UNKNOWN_SIGNER"))
        altered = SG.sign(body, self.key); altered["resource"] = "secrets"
        self.assertTrue(exchange(self.sock, altered).get("why", "").startswith("REQUEST_BAD_SIGNATURE"))
        k = self.kernel(RemotePeer(self.sock, keypair()))                                # a kernel whose key the peer does not know
        r = k.route("M", STEP, now=T0)
        self.assertEqual(r["state"], "REFUSED")
        self.assertTrue(r["why"].startswith("PEER_REFUSED: REQUEST_UNKNOWN_SIGNER"))
        self.assertEqual(self.executions("X:1") + self.executions("M:s1"), 0)            # nothing unverifiable was ever executed

    def test_tp05_a_duplicate_delivery_executes_once(self):
        self.start_peer()
        frame = SG.sign({"type": "EXECUTE", "requestId": "D:1", "action": "read", "resource": "status", "purpose": "audit"}, self.key)
        first, second = exchange(self.sock, frame), exchange(self.sock, frame)
        self.assertEqual((first["state"], second["state"], second.get("duplicate")), ("RESULT", "RESULT", True))
        self.assertEqual(first["result"], second["result"])
        self.assertEqual(self.executions("D:1"), 1)

    def test_tp06_a_kernel_process_that_dies_mid_mission_is_restored_elsewhere_and_resolved(self):
        self.start_peer()
        keyfile = os.path.join(self.d, "kernel.key")
        with open(keyfile, "w") as f:
            f.write(self.key[0].private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex())
        log = os.path.join(self.d, "kernel.log")
        crashed = subprocess.run([sys.executable, "-B", "-c", DRIVER, log, self.sock, keyfile, ROOT], env=dict(os.environ, PYTHONPATH=ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(crashed.returncode, 137, crashed.stderr[-300:])
        peer = RemotePeer(self.sock, self.key)
        r = DurableMicrokernel.restore(log, {"P": peer})                                  # THIS process restores what THAT process left
        self.assertEqual((r.missions["M"]["state"], [tuple(x) for x in r.restore_report["uncertainSteps"]]), ("OUTCOME_UNKNOWN", [("M", "s1")]))
        res = r.resolve("M", "s1", status_query=lambda m, s: peer.status("%s:%s" % (m, s)))
        self.assertEqual((res["resolution"], res["state"]), ("STATUS_QUERY", "SUCCEEDED"))
        self.assertEqual(self.executions("M:s1"), 1)
        self.assertTrue(r.route("M", STEP, now=T0)["why"].startswith("DUPLICATE_EXECUTION"))

    def test_tp07_a_hanging_peer_is_unknown_and_ends_with_a_human(self):
        self.start_peer("hang")
        peer = RemotePeer(self.sock, self.key, deadline=0.5)
        k = self.kernel(peer, durable=True)
        r = k.route("M", STEP, now=T0)
        self.assertEqual(r["state"], "OUTCOME_UNKNOWN")
        self.assertIn("SENT_NO_REPLY", str(r))
        res = k.resolve("M", "s1", status_query=lambda m, s: peer.status("%s:%s" % (m, s)))   # the hanging peer cannot answer either
        self.assertEqual((res["resolution"], res["state"]), ("HUMAN_ESCALATION", "OUTCOME_UNKNOWN"))


if __name__ == "__main__":
    unittest.main()
