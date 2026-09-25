"""SECRET SCAN (R-03-006): it finds every planted kind, its report never contains what it found, its fingerprints
cannot be linked across runs, and the repository itself is clean."""
import json
import os
import subprocess
import unittest

import harness  # noqa: F401
from umbrella.lab import secrets as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANTED = {  # clearly fake values, assembled at runtime so this file itself never matches a detector
    "PEM_PRIVATE_KEY": "-----BEGIN " + "PRIVATE KEY-----",
    "OPENSSH_PRIVATE_KEY": "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
    "AWS_ACCESS_KEY": "AKIA" + "Q" * 16,
    "GITHUB_TOKEN": "ghp_" + "a1B2" * 10,
    "SLACK_TOKEN": "xoxb-" + "12345-abcdefghij",
    "ASSIGNED_SECRET": "api_key = '" + "Zz9" * 8 + "'",
}
RAW = "f" * 32 + "0" * 32


class Secrets(unittest.TestCase):
    def test_ss01_every_planted_kind_is_found_and_none_is_leaked(self):
        files = [("config/%s.txt" % k, "x\n" + v + "\ny") for k, v in PLANTED.items()] + [("keys/founder.key", RAW + "\n")]
        report = S.scan(files)
        self.assertEqual(sorted({f["detector"] for f in report["findings"]}), sorted(list(PLANTED) + ["RAW_KEY_IN_KEY_FILE"]))
        dumped = json.dumps(report)
        for secret in ["Q" * 16, "a1B2" * 10, "12345-abcdefghij", "Zz9" * 8, RAW, "PRIVATE KEY"]:
            self.assertNotIn(secret, dumped)                       # the evidence does not carry what it found
        self.assertEqual(S.scan([("notes.txt", RAW)])["count"], 0)  # a hex line outside a key file is not a key

    def test_ss02_fingerprints_cannot_be_linked_across_runs(self):
        f = [("a.txt", PLANTED["AWS_ACCESS_KEY"])]
        self.assertNotEqual(S.scan(f)["findings"][0]["fingerprint"], S.scan(f)["findings"][0]["fingerprint"])

    def test_ss03_the_repository_holds_no_secret(self):
        tracked = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                                 cwd=os.environ.get("UMBRELLA_SOURCE_REPO", ROOT)
                                 if not os.path.isdir(os.path.join(ROOT, ".git")) else ROOT,
                                 capture_output=True, text=True, check=True).stdout.split()
        report = S.scan(S.files_under(ROOT, tracked))
        self.assertEqual(report["findings"], [])


if __name__ == "__main__":
    unittest.main()
