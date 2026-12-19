"""STANDING INTAKE ORDER battery (Order 02 §016-§023, §042, §076): quarantine, fingerprint, inventory without
extraction or execution, no skipped stage, holds that stop recovery, identities that must match."""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from tests._artifacts import needs  # UMBRELLA 2 Wave 1
import zipfile

import harness  # noqa: F401
from umbrella.portfolio import intake as I

from umbrella import paths as _paths  # noqa: E402
MIND_BUNDLE = _paths.mind_bundle()


def tmp(case):
    import shutil
    d = tempfile.mkdtemp(prefix="intake-test-")
    case.addCleanup(shutil.rmtree, d, True)                                    # F-U89: quarantine copies are removed
    return d


@needs('captain_mind', 'mind', 'mind_bundle')
class Intake(unittest.TestCase):
    def test_i01_the_state_machine_never_skips_or_executes_without_policy(self):
        r = {"stage": "KNOWN", "history": [], "holds": []}
        with self.assertRaises(I.IntakeRefused):
            I.advance(dict(r), "INVENTORIED", "e")                                  # skipping
        with self.assertRaises(I.IntakeRefused):
            I.advance(dict(r), "ARTIFACT_RECEIVED", "")                             # no evidence
        t = {"stage": "RECOVERED", "history": [], "holds": []}
        with self.assertRaises(I.IntakeRefused):
            I.advance(t, "TESTED", "ran the tests")                                 # executing without a policy
        self.assertEqual(I.advance(t, "TESTED", "ran the tests", execution_policy=True)["stage"], "TESTED")
        h = {"stage": "INVENTORIED", "history": [], "holds": ["SYMLINK: x"]}
        with self.assertRaises(I.IntakeRefused):
            I.advance(h, "RECOVERED", "cloned")                                     # a hold stops recovery

    def test_i02_a_real_artefact_is_fingerprinted_and_left_untouched(self):
        before = I.sha256(MIND_BUNDLE)
        q = tmp(self)
        r = I.receive("MIND", MIND_BUNDLE, q, {"tag": "mind-realfilm-repair-01-candidate", "commit": "47f41a4"})
        self.assertEqual((r["stage"], r["holds"]), ("INVENTORIED", []))
        self.assertEqual(r["fingerprint"]["fileSha256"], before)
        self.assertTrue(r["fingerprint"]["commit"].startswith("47f41a4"))
        self.assertEqual(I.sha256(MIND_BUNDLE), before)                             # the original is untouched
        qc = os.path.join(q, os.path.basename(MIND_BUNDLE))
        self.assertFalse(os.stat(qc).st_mode & 0o222)                               # the quarantined copy is read-only

    def test_i03_a_hostile_archive_is_flagged_never_extracted_and_held(self):
        d = tmp(self)
        hostile = os.path.join(d, "hostile.zip")
        with zipfile.ZipFile(hostile, "w") as z:
            z.writestr("ok/readme.txt", "hello")
            z.writestr("../escape.py", "print('out')")
            z.writestr("/abs.txt", "x")
            link = zipfile.ZipInfo("ok/link")
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(link, "/etc/passwd")
            exe = zipfile.ZipInfo("ok/run.sh")
            exe.external_attr = (stat.S_IFREG | 0o755) << 16
            z.writestr(exe, "#!/bin/sh\nrm -rf /\n")
            z.writestr("ok/inner.zip", "PK")
        q = os.path.join(d, "quarantine")
        r = I.receive("SOMETHING", hostile, q, {"sha256": I.sha256(hostile)})
        kinds = sorted(set(f.split(":")[0] for f in r["holds"]))
        self.assertEqual(kinds, ["EXECUTABLE", "PATH_ESCAPE", "SYMLINK"])
        self.assertEqual(r["inventory"]["nested"], ["ok/inner.zip"])
        self.assertFalse(os.path.exists(os.path.join(d, "escape.py")))              # nothing left the quarantine
        self.assertEqual(sorted(os.listdir(q)), ["hostile.zip"])                    # nothing was extracted at all
        with self.assertRaises(I.IntakeRefused):
            I.advance(r, "RECOVERED", "cloned")

    def test_i04_an_artefact_is_what_it_is_expected_to_be_or_it_waits(self):
        r = I.receive("LION_BEAT", MIND_BUNDLE, tmp(self), {"tag": "lion-beat-nextgen-candidate-4"})
        self.assertEqual(r["stage"], "ARTIFACT_RECEIVED")
        self.assertTrue(r["holds"][0].startswith("CANDIDATE_MISMATCH"))
        r = I.receive("SOMEONE", MIND_BUNDLE, tmp(self), None)
        self.assertEqual((r["stage"], r["holds"][0][:20]), ("ARTIFACT_RECEIVED", "IDENTITY_UNVERIFIED:"))


    def test_i05_intake_and_discovery_leave_nothing_behind(self):
        """F-U89: leaked clones filled the disk. Measure it: no intake-* or lions-* directory survives a call."""
        import sys
        from umbrella.portfolio import registry as R
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
        import portfolio_discovery as PD
        root = tempfile.gettempdir()
        count = lambda: sum(1 for n in os.listdir(root) if n.startswith(("intake-", "lions-")) and not n.startswith("intake-test-"))
        before = count()
        R.intake_git_bundle(MIND_BUNDLE, "3018537ed5e2cc9ae651870de77bd1a2ae88b798")
        PD.lions(MIND_BUNDLE)
        self.assertEqual(count(), before)


if __name__ == "__main__":
    unittest.main()
