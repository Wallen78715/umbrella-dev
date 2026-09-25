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


if __name__ == "__main__":
    unittest.main()
