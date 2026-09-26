"""ONE WRITER (R-03-006): positive and negative, including real commits through the hook in a scratch repository."""
import os
import shutil
import subprocess
import tempfile
import unittest

import harness  # noqa: F401
from umbrella.portfolio import writer as WR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def repo(case):
    d = tempfile.mkdtemp(prefix="writer-test-")
    case.addCleanup(shutil.rmtree, d, True)
    subprocess.run(["git", "init", "-q", d], check=True)
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "nobody")):
        subprocess.run(["git", "-C", d, "config", k, v], check=True)
    return d


def commit_as(d, who, name):
    with open(os.path.join(d, name), "w") as f:
        f.write(name)
    subprocess.run(["git", "-C", d, "add", name], check=True)
    env = dict(os.environ, UMBRELLA_WRITER=who)
    return subprocess.run(["git", "-C", d, "commit", "-q", "-m", name], env=env, capture_output=True, text=True)


class Writer(unittest.TestCase):
    def test_wr01_exactly_one_writer(self):
        d = repo(self)
        with self.assertRaises(WR.WriterConflict):
            WR.check(d, "builder")                                          # nobody holds it: nobody writes
        WR.acquire(d, "builder")
        WR.acquire(d, "builder")                                            # re-entrant for the holder
        for act in (WR.acquire, WR.check, WR.release):
            with self.subTest(act.__name__), self.assertRaises(WR.WriterConflict):
                act(d, "intruder")                                          # refused at every point
        self.assertTrue(WR.check(d, "builder"))
        WR.release(d, "builder")
        WR.acquire(d, "intruder")                                           # only after an explicit release
        self.assertEqual(WR.holder(d), "intruder")

    def test_wr02_the_hook_refuses_a_commit_by_anyone_but_the_holder(self):
        d = repo(self)
        WR.install_hook(d, ROOT)
        WR.acquire(d, "builder")
        refused = commit_as(d, "intruder", "a.txt")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("COMMIT REFUSED", refused.stdout + refused.stderr)
        log = subprocess.run(["git", "-C", d, "log", "--oneline"], capture_output=True, text=True).stdout
        self.assertEqual(log.strip(), "")                                   # nothing was committed
        self.assertEqual(commit_as(d, "builder", "b.txt").returncode, 0)    # the holder commits


    def test_wr03_a_stale_lock_is_never_reclaimed_silently(self):
        import json, time
        d = repo(self)
        WR.acquire(d, "builder")
        with self.assertRaises(WR.WriterConflict):
            WR.take_over_stale(d, "successor", "R-X", "builder gone")               # fresh: not stale
        later = time.time() + WR.STALE_AFTER + 3600
        self.assertTrue(WR.is_stale(d, now=later))
        with self.assertRaises(WR.WriterConflict):
            WR.take_over_stale(d, "successor", "", "builder gone", now=later)        # no ruling, no take-over
        WR.take_over_stale(d, "successor", "R-X", "builder gone", now=later)
        self.assertEqual(WR.holder(d), "successor")
        gd = subprocess.run(["git", "-C", d, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
        with open(os.path.join(gd, "umbrella-writer-audit.jsonl")) as f:
            audit = [json.loads(x) for x in f]
        self.assertEqual((audit[0]["from"], audit[0]["to"], audit[0]["ruling"]), ("builder", "successor", "R-X"))


    def test_wr06_only_declared_changes_can_be_committed(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import commit_checked as CC
        d = repo(self)
        for f in ("mine.py", "theirs.py"):
            with open(os.path.join(d, f), "w") as fh:
                fh.write(f)
        code, why = CC.commit(d, "mine only", ["mine.py"])
        self.assertEqual(code, 2)                                                 # another run's file is present
        self.assertIn("theirs.py", why)
        log = subprocess.run(["git", "-C", d, "log", "--oneline"], capture_output=True, text=True).stdout
        self.assertEqual(log.strip(), "")
        os.remove(os.path.join(d, "theirs.py"))
        self.assertEqual(CC.commit(d, "mine only", ["mine.py"])[0], 0)


if __name__ == "__main__":
    unittest.main()
