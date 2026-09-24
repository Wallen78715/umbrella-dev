"""WORK ENGINE (§014-§016, §021, §050-§056): jobs on registered projects, under authority, inside a scope, with proof.

  branch -> proof -> candidate -> approval gate          never: silent edits to anything live or frozen
A reversible work class may run under the Founder's STANDING BUILD AUTHORITY (directive §107, recorded as
USER_STATED). A gated class (distribution, publication, deployment, canon, commerce, external communication, freeze)
ends at AWAITING_APPROVAL: the engine can never approve it; only a signed Founder decision can. No agent reviews its
own work. An agent whose role is not canon cannot be assigned. A job's actual git diff must stay inside its scope.
"""
import fnmatch
import os
import subprocess

from ..ledger import Ledger
from ..federation.decision import verify_decision
from .registry import assignable

REVERSIBLE = ("repair", "refactor", "test", "document", "build", "analyze", "diagnose")
GATED = ("distribute", "publish", "deploy", "canon", "commerce", "external_communication", "freeze")
STANDING = "FOUNDER_STANDING_BUILD_AUTHORITY (directive §107; USER_STATED)"
STATUSES = ("PROPOSED", "QUEUED", "AUTHORIZED", "ASSIGNED", "RUNNING", "BLOCKED", "TESTING", "EVIDENCE_READY",
            "CANDIDATE_READY", "AWAITING_APPROVAL", "APPROVED", "APPROVED_BY_RULING", "REJECTED", "FAILED",
            "SUPERSEDED", "CLOSED")                                      # Order 02 §036 (+ ruling, superseded)
TRANSITIONS = {                                                         # nothing jumps; every step is recorded
    "PROPOSED": {"QUEUED", "REJECTED", "CLOSED"},
    "QUEUED": {"AUTHORIZED", "ASSIGNED", "BLOCKED", "SUPERSEDED", "CLOSED"},
    "AUTHORIZED": {"ASSIGNED", "BLOCKED", "SUPERSEDED"},
    "ASSIGNED": {"RUNNING", "BLOCKED", "SUPERSEDED"},
    "RUNNING": {"TESTING", "BLOCKED", "FAILED"},
    "BLOCKED": {"QUEUED", "ASSIGNED", "RUNNING", "FAILED", "CLOSED"},
    "TESTING": {"EVIDENCE_READY", "FAILED"},
    "EVIDENCE_READY": {"CANDIDATE_READY", "AWAITING_APPROVAL", "FAILED"},
    "CANDIDATE_READY": {"AWAITING_APPROVAL", "SUPERSEDED", "CLOSED"},
    "AWAITING_APPROVAL": {"APPROVED", "APPROVED_BY_RULING", "REJECTED", "SUPERSEDED"},
    "APPROVED": {"CLOSED"}, "APPROVED_BY_RULING": {"CLOSED"}, "REJECTED": {"CLOSED"}, "FAILED": {"CLOSED"},
    "SUPERSEDED": {"CLOSED"}, "CLOSED": set()}
EVENTS = ("JOB_CREATED", "JOB_ASSIGNED", "JOB_STATUS", "JOB_PROOF", "JOB_SCOPE", "JOB_APPROVAL", "JOB_SUPERSEDED",
          "JOB_APPROVED_BY_RULING", "JOB_EXECUTED")


class WorkRefused(PermissionError):
    pass


def _to(queue, job, new, **detail):
    """The ONLY way a job changes state: legal transitions only, each one written to the job ledger."""
    if new not in TRANSITIONS.get(job["status"], set()):
        raise WorkRefused("illegal job transition %s -> %s" % (job["status"], new))
    job["status"] = new
    queue.append("JOB_STATUS", correlation_id=job["jobId"], detail=dict(detail, status=new))
    return job


def create_job(queue, *, job_id, project, objective, origin, work_class, base, branch, allowed, forbidden,
               required_proof, gate=None, decision=None, founder_public_key=None):
    if work_class not in REVERSIBLE + GATED:
        raise WorkRefused("undeclared work class %r" % work_class)
    from .policy import standing_authority_allowed
    gated = work_class in GATED or gate in GATED or not standing_authority_allowed(project)   # §049 high assurance
    if work_class in GATED or not standing_authority_allowed(project):
        why = verify_decision(decision, founder_public_key, {"jobId": job_id}) if decision else ["NO_FOUNDER_DECISION"]
        if why:
            raise WorkRefused("a %s job needs a signed Founder decision: %s" % (work_class, why))
    if not allowed or not required_proof:
        raise WorkRefused("a job needs an allowed scope and a required proof")
    job = {"jobId": job_id, "project": project, "objective": objective, "origin": origin, "workClass": work_class,
           "authority": "FOUNDER_DECISION" if (work_class in GATED or not standing_authority_allowed(project)) else STANDING,
           "base": base, "branch": branch,
           "allowed": list(allowed), "forbidden": list(forbidden), "requiredProof": list(required_proof),
           "gate": gate, "gated": gated, "assignee": None, "reviewer": None, "status": "QUEUED", "evidence": []}
    queue.append("JOB_CREATED", correlation_id=job_id, detail=job)
    return job


def assign(queue, job, agent_manifest, reviewer_id):
    if not assignable(agent_manifest):
        raise WorkRefused("%s cannot receive work (%s)" % (agent_manifest["projectId"], agent_manifest["maturity"]["value"]))
    if reviewer_id == agent_manifest["projectId"]:
        raise WorkRefused("no agent reviews its own work (§099)")
    job.update(assignee=agent_manifest["projectId"], reviewer=reviewer_id)
    queue.append("JOB_ASSIGNED", correlation_id=job["jobId"], detail={"assignee": job["assignee"], "reviewer": reviewer_id})
    return _to(queue, job, "ASSIGNED")


def scope_violations(repo, base, branch, allowed, forbidden):
    """The job's REAL diff, checked against its scope -- what was changed, not what was intended."""
    # --no-renames: a moved file appears as its deletion AND its addition, so a job cannot carry a forbidden file out of
    # its place by renaming it into an allowed one (F-U78; --name-only showed only the new name of a rename)
    names = sorted(set(subprocess.run(["git", "diff", "--name-only", "--no-renames", "%s..%s" % (base, branch)], cwd=repo,
                                      capture_output=True, text=True, check=True).stdout.split()))
    v = [n for n in names if not any(fnmatch.fnmatch(n, a) for a in allowed)]
    v += [n for n in names if any(fnmatch.fnmatch(n, f) for f in forbidden)]
    return sorted(set(v)), names


def complete(queue, job, proofs, scope_problems):
    """Proofs and scope decide. A gated job stops at AWAITING_APPROVAL; the engine never approves."""
    if job["status"] == "ASSIGNED":
        _to(queue, job, "RUNNING")
    _to(queue, job, "TESTING")
    job["evidence"] = list(proofs)
    queue.append("JOB_PROOF", correlation_id=job["jobId"], detail={"proofs": proofs})
    queue.append("JOB_SCOPE", correlation_id=job["jobId"], detail={"violations": scope_problems})
    ok = all(p["passed"] for p in proofs) and len(proofs) >= len(job["requiredProof"]) and not scope_problems
    if not ok:
        return _to(queue, job, "FAILED")
    _to(queue, job, "EVIDENCE_READY")
    return _to(queue, job, "AWAITING_APPROVAL" if job["gated"] else "CANDIDATE_READY")


def approve(queue, job, decision, founder_public_key, used=None):
    if job["status"] != "AWAITING_APPROVAL":
        raise WorkRefused("only a job awaiting approval can be approved")
    if not decision:
        raise WorkRefused("approval refused: no decision object")
    why = verify_decision(decision, founder_public_key, {"jobId": job["jobId"]}, used=used)
    if why:
        raise WorkRefused("approval refused: %s" % why)
    queue.append("JOB_APPROVAL", correlation_id=job["jobId"], detail={"decisionId": decision["decision"]["decisionId"]})
    return _to(queue, job, "APPROVED")


def approve_by_ruling(queue, job, ruling):
    """Order 02 §066: until a Founder key exists, a WRITTEN Founder ruling may approve work inside programme scope.
    It is recorded as what it is -- a HUMAN_RECORD naming this exact job, identified by its source document's hash --
    and its state (APPROVED_BY_RULING) can never be mistaken for a signed approval (APPROVED)."""
    if job["status"] != "AWAITING_APPROVAL":
        raise WorkRefused("only a job awaiting approval can be approved")
    if not isinstance(ruling, dict) or not ruling.get("sourceSha256") or job["jobId"] not in ruling.get("ruling", ""):
        raise WorkRefused("a ruling must name this job and carry its source document's hash")
    job["approval"] = {"ruling": ruling["id"], "sourceSha256": ruling["sourceSha256"], "kind": "HUMAN_RECORD",
                       "signed": False}
    queue.append("JOB_APPROVED_BY_RULING", correlation_id=job["jobId"], detail=job["approval"])
    return _to(queue, job, "APPROVED_BY_RULING")


EXTERNAL_ACTIONS = ("email_sent", "listing_published", "artifact_published", "deployed", "manufactured",
                    "payment_made", "console_certified", "message_posted")


def record_execution(queue, job, detail):
    """What was actually done after approval, with its evidence. Only approved jobs execute. An EXTERNAL action
    (§084) counts as done only with a receipt from a real connector -- its response and how it was checked."""
    if job["status"] not in ("APPROVED", "APPROVED_BY_RULING"):
        raise WorkRefused("a %s job does not execute" % job["status"])
    if detail.get("externalAction") is not None:
        if detail["externalAction"] not in EXTERNAL_ACTIONS:
            raise WorkRefused("undeclared external action %r" % detail["externalAction"])
        r = detail.get("receipt")
        if not isinstance(r, dict) or not r.get("connector") or not r.get("response") or not r.get("verifiedBy"):
            raise WorkRefused("%s is not done without a connector receipt (connector, response, verifiedBy)"
                              % detail["externalAction"])
    job["execution"] = dict(detail)
    queue.append("JOB_EXECUTED", correlation_id=job["jobId"], detail=detail)
    return job


def supersede(queue, job, by_job_id):
    """A newer job replaces an unapproved one -- recorded, never silently dropped. Approved work is never superseded."""
    if job["status"] not in ("AWAITING_APPROVAL", "CANDIDATE_READY", "QUEUED", "ASSIGNED"):
        raise WorkRefused("a %s job cannot be superseded" % job["status"])
    job["supersededBy"] = by_job_id
    queue.append("JOB_SUPERSEDED", correlation_id=job["jobId"], detail={"by": by_job_id})
    return _to(queue, job, "SUPERSEDED")


def block(queue, job, why):
    return _to(queue, job, "BLOCKED", why=why)


def close(queue, job, why):
    return _to(queue, job, "CLOSED", why=why)


def queue_at(path):
    return Ledger(path, event_types=EVENTS)


def diagnose_review_kit(repo):
    """SELF-DIAGNOSTIC (§063): does the review kit reproduce the newest Umbrella candidate?"""
    listed = subprocess.run(["git", "tag", "-l", "umbrella-*"], cwd=repo, capture_output=True, text=True).stdout.split()
    # every candidate tag, however it ends (F-U73: "-candidate" and "-candidate-1" alike), newest by its number
    tags = sorted((t for t in listed if "candidate" in t and t.split("-")[1].isdigit()), key=lambda t: int(t.split("-")[1]))
    with open(os.path.join(repo, "docs", "review", "reproduce.sh")) as f:
        kit = [ln.split('"')[1] for ln in f if ln.startswith("TAG=")][0]
    newest = tags[-1] if tags else None
    return {"kitTargets": kit, "newestCandidate": newest, "stale": bool(newest and kit != newest)}
