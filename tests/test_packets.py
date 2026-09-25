"""X-04 PROOF-CARRYING WORK: packets verify against the repository and the job ledger, and a forger who re-seals a
tampered packet is still caught, because the verifier recomputes instead of trusting the packet (Order 02 §056)."""
import json
import os
import unittest

import harness  # noqa: F401
from umbrella.canonical import digest
from umbrella.portfolio import packet as PK, work as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git_repo():
    """Packets name immutable commits; verifying them needs a repository's objects. A mutation copy has no .git, so the
    harness names the source repository (F-U90). Absent both, fail loudly -- never skip a proof silently."""
    if os.path.isdir(os.path.join(ROOT, ".git")):
        return ROOT
    src = os.environ.get("UMBRELLA_SOURCE_REPO")
    if not src or not os.path.isdir(os.path.join(src, ".git")):
        raise RuntimeError("no git repository to verify packets against (set UMBRELLA_SOURCE_REPO)")
    return src


def load(jid):
    with open(os.path.join(ROOT, "docs", "portfolio", "packets", jid + ".json")) as f:
        return json.load(f)


def reseal(p, **changes):
    body = {k: v for k, v in p.items() if k != "packetDigest"}
    body.update(changes)
    body["packetDigest"] = digest(body)
    return body


class Packets(unittest.TestCase):
    def setUp(self):
        self.q = W.queue_at(os.path.join(ROOT, "docs", "portfolio", "jobs", "queue.jsonl"))

    def test_pk01_real_packets_verify_without_prose(self):
        for jid in ("JOB-0002", "JOB-0006", "JOB-0007"):
            with self.subTest(jid):
                self.assertEqual(PK.verify(git_repo(), load(jid), self.q), [])

    def test_pk02_a_resealed_forgery_is_still_caught(self):
        p = load("JOB-0007")
        v_ = PK.verify(git_repo(), dict(p, changedFiles=["tests/test_cockpit.py"]), self.q)
        self.assertTrue(v_ and v_[0].startswith("PACKET_DIGEST"), v_)
        cases = {"DIFFDIGEST": {"diffDigest": "0" * 64},
                 "CHANGEDFILES": {"changedFiles": sorted(p["changedFiles"])[:-1]},
                 "SCOPEVIOLATIONS": {"scopeViolations": ["umbrella/orchestrator.py"]},
                 "EVIDENCESHA256": {"evidenceSha256": dict(p["evidenceSha256"], **{"evidence/experiments/ui/cockpit-qa.json": "f" * 64})},
                 "TRAIL": {"trail": ["APPROVED"]}}
        for code, change in cases.items():
            with self.subTest(code):
                v = PK.verify(git_repo(), reseal(p, **change), self.q)                 # the forger re-sealed the packet ...
                self.assertTrue(any(x.startswith(code) for x in v), v)          # ... and is caught anyway
        self.assertEqual(PK.verify(git_repo(), reseal(p, head="0" * 40), self.q), ["COMMITS_MISSING: base or head is not in this repository"])


if __name__ == "__main__":
    unittest.main()
