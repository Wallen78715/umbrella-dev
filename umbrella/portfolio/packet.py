"""X-04 PROOF-CARRYING WORK (Order 02 §056): a job's evidence as a packet another system verifies WITHOUT prose.

The packet names exact commits (not branch names), the digest of the job's whole diff, the files it changed, its scope
check, the hashes of the evidence files its proofs cite, its ledger trail and its approval. verify() recomputes every
checkable field from the repository and the job ledger; any difference is a named MISMATCH.
"""
import hashlib
import subprocess

from ..canonical import digest
from .work import scope_violations


def _git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, check=True).stdout


def _facts(repo, base, head, allowed, forbidden, evidence_paths):
    diff = _git(repo, "diff", "--no-renames", "%s..%s" % (base, head))
    viol, names = scope_violations(repo, base, head, allowed, forbidden)
    ev = {}
    for p in evidence_paths:
        try:
            ev[p] = hashlib.sha256(_git(repo, "show", "%s:%s" % (head, p)).encode()).hexdigest()
        except subprocess.CalledProcessError:
            ev[p] = "ABSENT_AT_HEAD"
    return {"diffDigest": hashlib.sha256(diff.encode()).hexdigest(), "changedFiles": names,
            "scopeViolations": viol, "evidenceSha256": ev}


def make(repo, job, queue, evidence_paths=()):
    base = _git(repo, "rev-parse", job["base"] + "^{commit}").strip()
    head = _git(repo, "rev-parse", job["branch"] + "^{commit}").strip()
    trail = [e["detail"].get("status") for e in queue.events(job["jobId"]) if e["type"] == "JOB_STATUS"]
    body = {"jobId": job["jobId"], "project": job["project"], "workClass": job["workClass"], "base": base, "head": head,
            "allowed": job["allowed"], "forbidden": job["forbidden"], "status": job["status"], "trail": trail,
            "approval": job.get("approval"), "proofs": [p.get("proof") for p in job.get("evidence", [])],
            "outstandingUncertainty": ["reviewer: %s" % job.get("reviewer")] + (
                ["gated: awaiting the Founder"] if job["status"] == "AWAITING_APPROVAL" else []),
            **_facts(repo, base, head, job["allowed"], job["forbidden"], evidence_paths)}
    body["packetDigest"] = digest(body)
    return body


def verify(repo, packet, queue):
    """Every way the packet disagrees with the repository or the ledger. Empty list means VERIFIED."""
    v = []
    body = {k: x for k, x in packet.items() if k != "packetDigest"}
    if digest(body) != packet.get("packetDigest"):
        v.append("PACKET_DIGEST: the packet was altered after it was made")
    try:
        facts = _facts(repo, packet["base"], packet["head"], packet["allowed"], packet["forbidden"],
                       list(packet["evidenceSha256"]))
    except subprocess.CalledProcessError:
        return v + ["COMMITS_MISSING: base or head is not in this repository"]
    for k in ("diffDigest", "changedFiles", "scopeViolations", "evidenceSha256"):
        if facts[k] != packet[k]:
            v.append("%s: packet says %s, repository says %s" % (k.upper(), str(packet[k])[:60], str(facts[k])[:60]))
    trail = [e["detail"].get("status") for e in queue.events(packet["jobId"]) if e["type"] == "JOB_STATUS"]
    if trail[:len(packet["trail"])] != packet["trail"]:
        v.append("TRAIL: the job ledger does not show this sequence of states")
    return v
