#!/usr/bin/env python3
"""The ONLY way a job branch reaches the line (F-U76): refuses unless the job record is mergeable and its REAL diff
from its RECORDED base stays inside its scope. A failed or unscoped job cannot be merged by accident."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.portfolio import work as W  # noqa: E402

MERGEABLE = ("CANDIDATE_READY", "AWAITING_APPROVAL", "APPROVED", "APPROVED_BY_RULING")


def main(job_file):
    from umbrella.portfolio import writer as WR                 # R-03-006: only the lock holder merges
    WR.check(ROOT, os.environ.get("UMBRELLA_WRITER") or subprocess.run(["git", "config", "user.name"], cwd=ROOT,
             capture_output=True, text=True).stdout.strip())
    with open(job_file) as f:
        job = json.load(f)
    if job["status"] not in MERGEABLE:
        print("REFUSED: %s is %s; only %s may be merged" % (job["jobId"], job["status"], MERGEABLE))
        return 2
    viol, _ = W.scope_violations(ROOT, job["base"], job["branch"], job["allowed"], job["forbidden"])
    if viol:
        print("REFUSED: %s changes files outside its scope: %s" % (job["jobId"], viol))
        return 2
    subprocess.run(["git", "merge", "-q", "--no-ff", job["branch"], "-m", "Merge %s (%s): %s" % (
        job["jobId"], job["status"], job["objective"][:80])], cwd=ROOT, check=True)
    print("MERGED %s" % job["jobId"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
