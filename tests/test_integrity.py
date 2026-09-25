"""TRACK 2 §003 SOURCE STABILITY: a snapshot catches every way source can move during a run -- a tracked edit, a new
untracked file, a commit -- ignores only the run's own declared outputs, and a moved source invalidates evidence."""
import os
import shutil
import subprocess
import tempfile
import unittest

import harness  # noqa: F401
from umbrella.integrity import stability as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def scratch(case):
    d = tempfile.mkdtemp(prefix="stability-")
    case.addCleanup(shutil.rmtree, d, True)
    run = lambda *a: subprocess.run(["git", "-C", d, *a], check=True, capture_output=True)
    run("init", "-q"); run("config", "user.email", "t@example.invalid"); run("config", "user.name", "t")
    for f in ("a.py", "evidence.json"):
        with open(os.path.join(d, f), "w") as fh:
            fh.write(f)
    run("add", "."); run("commit", "-q", "-m", "base")
    return d, run


def write(d, f, text):
    with open(os.path.join(d, f), "w") as fh:
        fh.write(text)


class Stability(unittest.TestCase):
    def test_it01_every_movement_is_caught_and_only_own_outputs_are_ignored(self):
        d, run = scratch(self)
        own = ["evidence.json"]
        s0 = S.snapshot(d, own)
        write(d, "evidence.json", "the run's own output")                     # the run writing its evidence
        self.assertEqual(S.compare(s0, S.snapshot(d, own))["verdict"], "STABLE")
        write(d, "a.py", "edited during the run")                             # a tracked edit
        self.assertEqual(S.compare(s0, S.snapshot(d, own))["moved"], ["worktree"])
        write(d, "a.py", "a.py")
        self.assertEqual(S.compare(s0, S.snapshot(d, own))["verdict"], "STABLE")   # restored exactly: stable again
        write(d, "new.py", "x")                                               # a new untracked file
        self.assertEqual(S.compare(s0, S.snapshot(d, own))["moved"], ["worktree"])
        s1 = S.snapshot(d, own)
        write(d, "new.py", "y")                                               # an untracked file's CONTENT changes
        self.assertEqual(S.compare(s1, S.snapshot(d, own))["moved"], ["worktree"])
        run("add", "new.py"); run("commit", "-q", "-m", "moved")               # a commit during the run
        self.assertEqual(S.compare(s0, S.snapshot(d, own))["moved"][:2], ["commit", "tree"])

    def test_it02_a_moved_source_invalidates_even_a_passing_run(self):
        still = {"stable": True}
        moved = {"stable": False}
        self.assertTrue(S.evidence_ok(True, still))
        self.assertFalse(S.evidence_ok(True, moved))
        self.assertEqual(S.verdict(True, moved), "INVALID_SOURCE_MOVED")
        self.assertEqual(S.verdict(False, still), "FAIL")

    def test_it03_every_evidence_producer_records_stability(self):
        for rel in ("scripts/gate.py", "tests/mutation.py", "tests/reachability.py"):
            with open(os.path.join(ROOT, rel)) as f:
                src = f.read()
            with self.subTest(rel):
                self.assertEqual(src.count(".snapshot(ROOT"), 2)                # start AND end
                self.assertIn(".evidence_ok(", src)                            # the exit status depends on it


    def test_it04_no_machine_bound_path_in_the_code(self):
        """Track 2 §063: a path to one builder's machine is a portability defect (D-T2-001, D-T2-006)."""
        import re
        bad = re.compile("/" + "home/|/" + "mnt/|/" + "tmp/")                # assembled: this test never matches itself
        found = []
        for top in ("umbrella", "scripts", "tests", "founder-kit"):
            for dp, _, fs in os.walk(os.path.join(ROOT, top)):
                for f in fs:
                    if f.endswith((".py", ".sh", ".md")):
                        with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                            for n, line in enumerate(fh, 1):
                                if bad.search(line):
                                    found.append("%s:%d" % (os.path.relpath(os.path.join(dp, f), ROOT), n))
        self.assertEqual(found, [])
        # and BEHAVIOURALLY: with no variable set, every location resolves inside the workspace -- nothing is guessed
        from unittest import mock
        from umbrella import paths
        names = ("UMBRELLA_MIND_ROOT", "UMBRELLA_WBX_ROOT", "UMBRELLA_CAPTAIN_ROOT", "UMBRELLA_MIND_BUNDLE",
                 "UMBRELLA_WBX_BUNDLE", "UMBRELLA_OUTPUTS_DIR")
        with mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k not in names}, clear=True):
            resolved = [paths.frozen("mind"), paths.frozen("whiteboxx"), paths.frozen("captain_mind"),
                        paths.mind_bundle(), paths.wbx_bundle()]
            self.assertTrue(all(r.startswith(paths.WORKSPACE + os.sep) for r in resolved), resolved)
            self.assertIsNone(paths.outputs_dir())


if __name__ == "__main__":
    unittest.main()
