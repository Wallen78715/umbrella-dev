"""ONE WRITER AT A TIME ON A DURABLE LOG: the newest writer wins and an older one -- a zombie -- is FENCED before it can
execute anything, in-process and across a real process boundary; a refused route leaves no phantom execution; a takeover
cuts a torn tail but refuses a corrupt log; racing writers never interleave the chain."""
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
from umbrella.lab.durable.kernel import DurableLog, DurableMicrokernel, FencedWriter, LogCorrupt  # noqa: E402
from umbrella.lab.microkernel.calculus import Grant  # noqa: E402

T0 = 1_000_000.0
ZOMBIE = r"""
import os, sys, time
sys.path.insert(0, sys.argv[1])
from umbrella.lab.durable.kernel import DurableMicrokernel, FencedWriter
from umbrella.lab.microkernel.calculus import Grant
log, calls, ready, go = sys.argv[2:6]
def peer(a, r, p):
    with open(calls, "a") as f:
        f.write(r + "\n")
    return {"result": "did " + r, "sideEffects": "NONE"}
k = DurableMicrokernel(log)
k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=peer)
for s in ("s1", "s2"):
    k.issue(Grant("A", "read", s, ["audit"]))
k.prepare("M", "READ_ONLY", "A", []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
k.route("M", {"id": "s1", "who": "A", "action": "read", "resource": "s1", "purpose": "audit", "peer": "P"}, now=1000000.0)
open(ready, "w").close()
t = time.time() + 20
while not os.path.exists(go) and time.time() < t:
    time.sleep(0.02)
try:
    k.route("M", {"id": "s2", "who": "A", "action": "read", "resource": "s2", "purpose": "audit", "peer": "P"}, now=1000000.0)
except FencedWriter:
    os._exit(42)                                                             # fenced: the zombie stops without executing
os._exit(0)
"""


class Writers(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="u2w-"); self.addCleanup(shutil.rmtree, self.d, True)
        self.log, self.calls = os.path.join(self.d, "k.log"), []

    def peer(self, a, r, p):
        self.calls.append(r)
        return {"result": "did " + r, "sideEffects": "NONE"}

    def kernel(self, grants=("s1", "s2")):
        k = DurableMicrokernel(self.log)
        k.register_identity("A", "pk"); k.register_identity("P", "pk", handler=self.peer)
        for s in grants:
            k.issue(Grant("A", "read", s, ["audit"]))
        k.prepare("M", "READ_ONLY", "A", []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
        return k

    @staticmethod
    def step(s):
        return {"id": s, "who": "A", "action": "read", "resource": s, "purpose": "audit", "peer": "P"}

    def test_wr01_the_newest_writer_wins_and_the_zombie_is_fenced_before_it_executes(self):
        a = self.kernel()
        a.route("M", self.step("s1"), now=T0)
        b = DurableMicrokernel.restore(self.log, {"P": self.peer})                          # the replacement takes over
        with self.assertRaises(FencedWriter):
            a.route("M", self.step("s2"), now=T0)                                            # the zombie
        self.assertEqual(self.calls, ["s1"])                                                 # s2 never reached the peer
        c = DurableMicrokernel.restore(self.log, {"P": self.peer})
        self.assertEqual(c.restore_report["writerEpochs"], [1, 2, 3])
        self.assertNotIn("chainBrokenAtLine", c.restore_report)
        self.assertEqual(b.wal.epoch, 2)

    def test_wr02_a_zombie_kernel_process_is_fenced_across_a_process_boundary(self):
        calls, ready, go = (os.path.join(self.d, x) for x in ("calls", "ready", "go"))
        z = subprocess.Popen([sys.executable, "-B", "-c", ZOMBIE, ROOT, self.log, calls, ready, go], env=dict(os.environ, PYTHONPATH=ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(lambda: (z.poll() is None and z.kill(), z.wait(), z.stderr.close()))
        t = time.time() + 20
        while not os.path.exists(ready):
            self.assertLess(time.time(), t, "the zombie process did not start")
            time.sleep(0.02)
        b = DurableMicrokernel.restore(self.log, {"P": self.peer})                          # a replacement IN ANOTHER PROCESS takes over
        open(go, "w").close()
        self.assertEqual(z.wait(timeout=20), 42)                                             # fenced
        with open(calls) as f:
            self.assertEqual(f.read().split(), ["s1"])                                       # the zombie never executed s2
        self.assertEqual((b.wal.epoch, DurableMicrokernel.restore(self.log).restore_report["writerEpochs"]), (2, [1, 2, 3]))

    def test_wr03_a_refused_route_leaves_no_phantom_execution(self):
        k = self.kernel(grants=("s1",))
        self.assertTrue(k.route("M", self.step("s2"), now=T0)["why"].startswith("AUTHORITY_DENIED"))
        r = DurableMicrokernel.restore(self.log, {"P": self.peer})
        self.assertEqual(r.restore_report["uncertainSteps"], [])                             # nothing ran, nothing is uncertain
        r.issue(Grant("A", "read", "s2", ["audit"]))
        r.prepare("M2", "READ_ONLY", "A", []); r.transition("M2", "AUTHORIZED"); r.transition("M2", "RUNNING")
        self.assertEqual(r.route("M2", self.step("s2"), now=T0)["state"], "RESULT")
        self.assertNotIn(("M", "s2"), r.executed)

    def test_wr04_a_takeover_cuts_a_torn_tail_but_refuses_a_corrupt_log(self):
        k = self.kernel()
        k.route("M", self.step("s1"), now=T0)
        with open(self.log, "a") as f:
            f.write('{"kind": "ROUTE", "half a rec')                                        # a crash mid-write
        r = DurableMicrokernel.restore(self.log, {"P": self.peer})
        self.assertTrue(r.restore_report.get("tornTailTruncated"))
        r.prepare("M3", "READ_ONLY", "A", []); r.transition("M3", "AUTHORIZED"); r.transition("M3", "RUNNING")
        r.route("M3", self.step("s2"), now=T0)
        again = DurableMicrokernel.restore(self.log)
        self.assertFalse(again.restore_report["tornTailDiscarded"]); self.assertNotIn("corruptAtLine", again.restore_report)
        with open(self.log) as f:
            lines = f.read().splitlines()
        lines.insert(3, "not a record")                                                      # corruption in the MIDDLE
        with open(self.log, "w") as f:
            f.write("\n".join(lines) + "\n")
        size = os.path.getsize(self.log)
        with self.assertRaisesRegex(LogCorrupt, "LOG_CORRUPT"):
            DurableMicrokernel.restore(self.log)
        self.assertEqual(os.path.getsize(self.log), size)                                    # nothing was truncated

    def test_wr05_racing_writers_never_interleave_the_chain(self):
        a = self.kernel()
        b = DurableMicrokernel.restore(self.log, {"P": self.peer})
        fenced, wrote = [], []

        def old():
            for i in range(20):
                try:
                    a._wal("NOTE", n=i)
                except FencedWriter:
                    fenced.append(i)

        def new():
            for i in range(20):
                b._wal("NOTE", n=i); wrote.append(i)
        ts = [threading.Thread(target=old), threading.Thread(target=new)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual((len(fenced), len(wrote)), (20, 20))
        recs, report = DurableLog.load(self.log)
        self.assertEqual({k: v for k, v in report.items() if k in ("chainBrokenAtLine", "corruptAtLine")}, {})
        self.assertEqual(sum(1 for r in recs if r["kind"] == "NOTE"), 20)


if __name__ == "__main__":
    unittest.main()
