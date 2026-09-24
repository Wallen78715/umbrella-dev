"""PORTFOLIO KNOWLEDGE (§025, §028-§029, §041-§042, §057, §078, §089, §114).

Everything here is DERIVED from the registry and carries the facts it was derived from. It never invents readiness,
never starts work, and never answers a question the registry cannot support -- that answer is UNKNOWN.
"""
import json
import os

from .registry import Registry, assignable

BLOCKER_CLASSES = ("ARTIFACT_MISSING", "EXTERNAL", "CAPABILITY_GAP", "DOCUMENTATION", "UNKNOWN")

READINESS_DIMENSIONS = ("technology", "recoverability", "tests", "security", "integration", "independent_assurance",
                        "external")
REVIEW_STATES = ("NOT_REQUIRED", "NOT_STARTED", "PREPARING", "READY_FOR_REVIEW", "IN_REVIEW", "FINDINGS_RECEIVED",
                 "ADJUDICATION", "REPAIR", "REVIEW_COMPLETE")
QUEUE_GROUPS = ("repair", "build", "review", "external_blocker", "founder_decision", "experiment", "integration",
                "commercial")


def blocker_class(b):
    head = b.split(":", 1)[0]
    return head if head in BLOCKER_CLASSES else "UNKNOWN"


def _missing(m):
    return any(blocker_class(b) == "ARTIFACT_MISSING" for b in m["blockers"])


def readiness(m, reproductions=None):
    """Per dimension: READY only with an OBSERVED fact behind it; otherwise NOT_READY, BLOCKED or UNKNOWN.
    'tests' is READY only if an intake REPRODUCED the project's own battery and every run passed."""
    r = {d: "UNKNOWN" for d in READINESS_DIMENSIONS}
    classes = {blocker_class(b) for b in m["blockers"]}
    if _missing(m):
        r.update(recoverability="BLOCKED", external="BLOCKED")
        return r
    if m["recovery"]["class"] == "OBSERVED":
        r["recoverability"] = "READY"
    if m["maturity"]["class"] == "OBSERVED":
        r["technology"] = "READY" if "CAPABILITY_GAP" not in classes else "PARTIAL"
    rep = (reproductions or {}).get(m["projectId"])
    if rep and rep.get("runs"):
        r["tests"] = "READY" if all(x["returncode"] == 0 for x in rep["runs"]) and rep.get("clean_after") else "NOT_READY"
    r["independent_assurance"] = "NOT_READY"          # nothing in the portfolio has been independently reviewed
    r["external"] = "BLOCKED" if "EXTERNAL" in classes else ("UNKNOWN" if "UNKNOWN" in classes else "READY")
    return r


def review_status(m, kit_projects=("UMBRELLA",)):
    if m["class"] == "AGENT":
        return "NOT_REQUIRED"
    if m["projectId"] in kit_projects:
        return "READY_FOR_REVIEW"                     # a reproduction kit exists; no review has happened
    return "NOT_STARTED"


def approvals(jobs):
    """Founder approvals owed, DERIVED from the job records: every job awaiting approval, nothing superseded."""
    return [{"project": j["project"], "item": "approve %s (%s): %s" % (j["jobId"], j["gate"] or j["workClass"], j["objective"]),
             "because": "job AWAITING_APPROVAL"} for j in jobs if j.get("status") == "AWAITING_APPROVAL"]


def work_queue(reg, open_decisions, jobs=()):
    """The portfolio's work, grouped. Items are QUEUED, never started: scheduling belongs to HQ and the Founder."""
    q = {g: [] for g in QUEUE_GROUPS}
    q["founder_decision"].extend(approvals(jobs))
    for m in reg.all():
        pid = m["projectId"]
        if m["class"] == "AGENT" and m["maturity"]["value"] == "ROLE_CANON_REQUIRED":
            q["founder_decision"].append({"project": pid, "item": "confirm or supply this agent's role canon",
                                          "because": "maturity ROLE_CANON_REQUIRED"})
        elif _missing(m):
            q["external_blocker"].append({"project": pid, "item": "supply the frozen artefact (bundle, checksum, "
                                          "interface contract)", "because": "ARTIFACT_MISSING"})
        else:
            route = {"DOCUMENTATION": "repair", "CAPABILITY_GAP": "build", "EXTERNAL": "external_blocker",
                     "UNKNOWN": "founder_decision"}
            for b in m["blockers"]:
                q[route.get(blocker_class(b), "founder_decision")].append({"project": pid, "item": b,
                                                                          "because": "blocker class %s" % blocker_class(b)})
            if review_status(m) in ("NOT_STARTED", "READY_FOR_REVIEW") and m["class"] != "AGENT":
                q["review"].append({"project": pid, "item": "independent review", "because": review_status(m)})
    for d in open_decisions:
        q["founder_decision"].append(d)
    for g in q.values():
        for item in g:
            item["status"] = "QUEUED"
    return q


def relationships(reg):
    """Only relationships recorded WITH evidence in a manifest. Nothing is inferred from names."""
    out = []
    for m in reg.all():
        for r in m["relationships"]:
            if r.get("evidence"):
                out.append({"from": m["projectId"], "type": r["type"], "to": r["target"], "evidence": r["evidence"]})
    return out


ANSWERS = {
    "what_is_blocked_externally": lambda reg: sorted(m["projectId"] for m in reg.all() if _missing(m)),
    "what_is_verified_here": lambda reg: sorted(m["projectId"] for m in reg.all() if m["source"]["class"] == "OBSERVED"),
    "what_is_missing_independent_review": lambda reg: sorted(m["projectId"] for m in reg.all()
                                                             if review_status(m) != "NOT_REQUIRED"),
    "which_agents_can_take_work": lambda reg: sorted(m["projectId"] for m in reg.all() if assignable(m)),
}


def connected(matrix):
    """Derived from the connection matrix's evidence cells -- never written by hand."""
    return sorted("%s -> %s" % (a, b) for a, row in matrix.items() for b, c in row.items()
                  if c["state"] == "CONNECTED" and c.get("evidence"))


def ask(reg, question, matrix=None):
    """§041: a Founder question maps to a DECLARED query over registry evidence; anything else is UNKNOWN."""
    if question == "what_is_connected":
        if matrix is None:
            return {"question": question, "answer": "UNKNOWN", "why": "no connection matrix supplied"}
        return {"question": question, "answer": connected(matrix), "derivedFrom": "CONNECTION-MATRIX evidence cells"}
    fn = ANSWERS.get(question)
    if fn is None:
        return {"question": question, "answer": "UNKNOWN", "why": "no declared query answers this from registry evidence",
                "declaredQuestions": sorted(list(ANSWERS) + ["what_is_connected"])}
    return {"question": question, "answer": fn(reg), "derivedFrom": "docs/portfolio/registry (%d manifests)" % len(reg.all())}


# ---------------------------------------------------------------------------------------------- §028 / §029
# Each opportunity is ADVISORY (builder-derived): it names the observed evidence it rests on, the risk, and the
# cheapest prototype. None is started; none moves authority; none copies a product.
OPPORTUNITIES = [
    {"source": "UMBRELLA (tests/reachability.py, cross-process probe)", "destination": "WHITEBOXX",
     "opportunity": "re-run WHITEBOXX's own kernel mutation campaign under the reachability probe -- its 24 mutant "
                    "receipts exist but were never re-run by anyone else (F-U51)",
     "evidence": "evidence/kernel-requalification.json; tests/probe/sitecustomize.py",
     "risk": "none to WHITEBOXX: runs in a disposable clone", "cheapestPrototype": "one mutant, one owner, one probe",
     "result": "EXECUTED as X-01: 343/343 kernel mutants re-killed by WHITEBOXX's own harness, identical to its receipts; "
               "343/343 targets MEASURED reachable (the receipts assert it as a literal). Advice to WHITEBOXX: measure it.",
     "state": "ADVISORY"},
    {"source": "CAPTAIN_MIND (hash-chained audit ledger, verified by its own status())", "destination": "UMBRELLA",
     "opportunity": "a shared evidence-chain CONTRACT (not shared code) so UMBRELLA can cross-verify Captain's audit "
                    "chain the way it verifies its own",
     "evidence": "captain status(): audit_entries verified; umbrella/ledger.py verify()/verify_disk()",
     "risk": "coupling two chains; each must stay sovereign", "cheapestPrototype": "read Captain's chain head via status()",
     "state": "ADVISORY"},
    {"source": "CAPTAIN_MIND (EBRAHIM-only command authority)", "destination": "UMBRELLA (Founder decision objects)",
     "opportunity": "one Founder-authority contract so a Captain command could carry a signed Founder decision",
     "evidence": "captain_mind/contract.py privilege check; umbrella/federation/decision.py",
     "risk": "authority confusion between two systems -- needs a Founder ruling before any prototype",
     "cheapestPrototype": "none until the Founder rules", "state": "ADVISORY"},
]


def serendipity():
    return [dict(o) for o in OPPORTUNITIES]


def recovery_map(reg, reproductions=None, expectations=None, queue=None):
    """Order 02 §079 / §022: can each project be reproduced from artefacts alone? Every column is derived; RECOVERABLE
    needs an OBSERVED recovery, "files exist" is never enough, and an expected identity is not an available one."""
    out = {}
    first_action = {}
    for group, items in (queue or {}).items():
        for i in items:
            first_action.setdefault(i["project"], "%s: %s" % (group, i["item"][:70]))
    for m in reg.all():
        if m["class"] == "AGENT":
            continue
        pid, src = m["projectId"], m["source"]
        observed = src["class"] == "OBSERVED"
        exp = (expectations or {}).get(pid)
        out[pid] = {
            "artifactAvailable": "YES" if observed else ("NO" if _missing(m) else "UNKNOWN"),
            "canonicalCandidate": ("KNOWN %s" % src["value"]["commit"][:7]) if observed and isinstance(src["value"], dict)
                                  and src["value"].get("commit") else (("EXPECTED %s (not verified)" % (exp.get("tag") or exp.get("commit")))
                                  if exp and (exp.get("tag") or exp.get("commit")) else "UNKNOWN"),
            "recovery": "RECOVERABLE" if m["recovery"]["class"] == "OBSERVED" else
                        ("NOT_RECOVERABLE_HERE" if _missing(m) else "UNKNOWN"),
            "checksum": (src["value"].get("sha256", "")[:16] or "UNKNOWN") if observed and isinstance(src["value"], dict)
                        else "UNKNOWN",
            "tests": readiness(m, reproductions)["tests"],
            "currentAction": first_action.get(pid, "none queued")}
    return out
