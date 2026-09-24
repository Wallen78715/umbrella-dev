"""WORK ENGINE battery: authority, assignment, real-diff scope, and a gate the engine can never open itself."""
import os
import subprocess
import tempfile
import time
import unittest

from harness import F
from umbrella import claims as CL
from umbrella.canonical import canonical
from umbrella.portfolio import registry as R, work as W


def write(path, text):
    with open(path, "w") as f:
        f.write(text)


def job(q, **kw):
    base = dict(job_id="JOB-T", project="P", objective="o", origin="test", work_class="repair", base="b", branch="x",
                allowed=["docs/*"], forbidden=["src/*"], required_proof=["tests pass"])
    base.update(kw)
    return W.create_job(q, **base)


def agent(pid="BUILDER", maturity="FUNCTIONAL"):
    a = R.new_manifest(pid, pid, "AGENT", maturity=maturity)
    return R.observe(a, "maturity", maturity, "test") if maturity != "ROLE_CANON_REQUIRED" else a


class Work(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.q = W.queue_at(os.path.join(self.d, "q.jsonl"))

    def test_w01_authority(self):
        self.assertEqual(job(self.q)["authority"], W.STANDING)                        # reversible: standing authority
        with self.assertRaises(W.WorkRefused):
            job(self.q, job_id="JOB-P", work_class="publish")                          # gated, no Founder decision
        with self.assertRaises(W.WorkRefused):
            job(self.q, job_id="JOB-N", allowed=[])                                    # no scope, no job

    def test_w02_assignment(self):
        j = job(self.q)
        lion = R.new_manifest("AI_LION_01", "AI Lion 01", "AGENT", maturity="ROLE_CANON_REQUIRED",
                              maturity_class="UNKNOWN")
        with self.assertRaises(W.WorkRefused):
            W.assign(self.q, j, lion, "REVIEWER")
        with self.assertRaises(W.WorkRefused):
            W.assign(self.q, j, agent(), "BUILDER")                                    # reviewing its own work
        self.assertEqual(W.assign(self.q, j, agent(), "REVIEWER")["status"], "ASSIGNED")

    def test_w03_scope_is_the_real_diff(self):
        r = os.path.join(self.d, "repo")
        g = lambda *a: subprocess.run(["git", *a], cwd=r, check=True, capture_output=True)
        os.makedirs(os.path.join(r, "docs"))
        os.makedirs(os.path.join(r, "src"))
        g("init", "-q")
        g("config", "user.email", "t@t")
        g("config", "user.name", "t")
        for p in ("docs/a.md", "src/b.py"):
            write(os.path.join(r, p), "x\n")
        g("add", "-A")
        g("commit", "-q", "-m", "base")
        g("checkout", "-q", "-b", "job")
        write(os.path.join(r, "docs/a.md"), "y\n")
        g("commit", "-qam", "in scope")
        self.assertEqual(W.scope_violations(r, "master", "job", ["docs/*"], ["src/*"])[0], [])
        write(os.path.join(r, "src/b.py"), "sneaky\n")
        g("commit", "-qam", "out of scope")
        self.assertEqual(W.scope_violations(r, "master", "job", ["docs/*"], ["src/*"])[0], ["src/b.py"])
        # a path the ALLOWED globs admit is still refused if it is FORBIDDEN (the forbid check is not a shadow)
        self.assertEqual(W.scope_violations(r, "master", "job", ["*"], ["src/*"])[0], ["src/b.py"])
        g("checkout", "-q", "-b", "mover", "master")
        g("mv", "src/b.py", "docs/b.py")                      # a forbidden file carried into the allowed area
        g("commit", "-qm", "move")
        self.assertEqual(W.scope_violations(r, "master", "mover", ["docs/*"], ["src/*"])[0], ["src/b.py"])

    def test_w04_the_engine_never_opens_a_gate(self):
        pub = F.generate_keypair(os.path.join(self.d, "f.key"))
        j = job(self.q, gate="distribute")
        W.assign(self.q, j, agent(), "REVIEWER")
        W.complete(self.q, j, [{"proof": "tests pass", "passed": True}], [])
        self.assertEqual(j["status"], "AWAITING_APPROVAL")
        with self.assertRaises(W.WorkRefused):
            W.approve(self.q, j, None, pub)
        d = {"decisionId": "DEC-1", "authority": "FOUNDER", "decision": "approve", "scope": {"jobId": "JOB-T"},
             "issuedAt": time.time(), "expiresAt": time.time() + 60, "reversibility": "REVERSIBLE",
             "authorityType": "FOUNDER_CHANNEL", "contextDigest": "0" * 64}
        forged = {"decision": d, "signature": CL._key(os.path.join(self.d, "ai.key")).sign(canonical(d)).hex()}
        with self.assertRaises(W.WorkRefused):
            W.approve(self.q, j, forged, pub)
        real = {"decision": d, "signature": CL._key(os.path.join(self.d, "f.key")).sign(canonical(d)).hex()}
        self.assertEqual(W.approve(self.q, j, real, pub)["status"], "APPROVED")

    def test_w05_failed_proof_or_scope_fails_the_job(self):
        j = W.assign(self.q, job(self.q), agent(), "REVIEWER")
        self.assertEqual(W.complete(self.q, j, [{"proof": "tests pass", "passed": False}], [])["status"], "FAILED")
        j2 = W.assign(self.q, job(self.q, job_id="JOB-S"), agent(), "REVIEWER")
        self.assertEqual(W.complete(self.q, j2, [{"proof": "tests pass", "passed": True}], ["src/b.py"])["status"],
                         "FAILED")
        self.assertIsNone(self.q.verify())                    # the job ledger is chained, and callers mutating
        self.assertEqual(self.q.events("JOB-T")[0]["detail"]["status"], "QUEUED")      # their job cannot rewrite it


    def test_w06_the_self_check_sees_every_candidate_tag(self):
        r = os.path.join(self.d, "kitrepo")
        os.makedirs(os.path.join(r, "docs", "review"))
        g = lambda *a: subprocess.run(["git", *a], cwd=r, check=True, capture_output=True)
        g("init", "-q")
        g("config", "user.email", "t@t")
        g("config", "user.name", "t")
        write(os.path.join(r, "docs", "review", "reproduce.sh"), 'TAG="umbrella-07-two-brain-synergy-candidate"\n')
        g("add", "-A")
        g("commit", "-q", "-m", "kit")
        for t in ("umbrella-07-two-brain-synergy-candidate", "umbrella-08-federation-candidate-1"):
            g("tag", t)
        d = W.diagnose_review_kit(r)
        self.assertEqual((d["newestCandidate"], d["stale"]), ("umbrella-08-federation-candidate-1", True))


    def test_w07_no_one_line_success_and_no_illegal_transition(self):
        j = job(self.q, job_id="JOB-L")
        with self.assertRaises(W.WorkRefused):
            W.complete(self.q, j, [{"proof": "tests pass", "passed": True}], [])      # nobody was assigned
        W.assign(self.q, j, agent(), "REVIEWER")
        W.complete(self.q, j, [{"proof": "tests pass", "passed": True}], [])
        trail = [e["detail"]["status"] for e in self.q.events("JOB-L") if e["type"] == "JOB_STATUS"]
        self.assertEqual(trail, ["ASSIGNED", "RUNNING", "TESTING", "EVIDENCE_READY", "CANDIDATE_READY"])
        for bad in ("APPROVED", "RUNNING", "QUEUED"):
            with self.subTest(bad), self.assertRaises(W.WorkRefused):
                W._to(self.q, dict(j), bad)                                              # no jumping back or ahead
        self.assertEqual(W.close(self.q, j, "done")["status"], "CLOSED")
        with self.assertRaises(W.WorkRefused):
            W._to(self.q, j, "RUNNING")                                                  # CLOSED is final


if __name__ == "__main__":
    unittest.main()
