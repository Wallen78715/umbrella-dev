"""SYNERGY PATTERN 001 -- EXTERNAL CLAIM VALIDATION (Order 02 §008-§012), project-agnostic.

A sovereign system says something about its own evidence; Umbrella checks it independently.
  CORRECT     the claim matches what was measured
  INCOMPLETE  the claim cannot be confirmed because it was never measured (advice: measure it)
  FALSE       the measurement contradicts the claim (a finding)
§011: REACHED (a line ran) and KILLED (the owning check failed on the mutant) are separate facts in separate fields,
and neither is ever inferred from the other. Adapters turn each project's own records into the common schema.
"""
EVIDENCE_FIELDS = ("mutantId", "project", "candidate", "property", "location", "appliedUniquely", "owningCheck",
                   "owningCheckFailed", "otherChecksFailed", "crashed", "restored", "reached")


def record(**kw):
    missing = set(EVIDENCE_FIELDS) - set(kw)
    extra = set(kw) - set(EVIDENCE_FIELDS)
    if missing or extra:
        raise ValueError("mutation evidence fields differ from the standard: missing %s, extra %s"
                         % (sorted(missing), sorted(extra)))
    return dict(kw)


def check(claimed, measured):
    """claimed: what the project asserts (True/False/None). measured: what was observed (True/False/None=unmeasured)."""
    if measured is None:
        return "INCOMPLETE"
    return "CORRECT" if claimed == measured else "FALSE"


def validate(records, claims):
    """claims: {mutantId: {"reached": claimed-or-None, "killed": claimed-or-None}}. One verdict per claimed field."""
    by_id = {r["mutantId"]: r for r in records}
    out = []
    for mid, c in sorted(claims.items()):
        r = by_id.get(mid)
        for field, measured_key in (("reached", "reached"), ("killed", "owningCheckFailed")):
            if c.get(field) is None:
                continue
            m = None if r is None else r[measured_key]
            out.append({"mutantId": mid, "claim": field, "asserted": c[field], "measured": m,
                        "verdict": check(c[field], m)})
    return out


def summary(verdicts):
    s = {}
    for v in verdicts:
        s.setdefault(v["claim"], {}).setdefault(v["verdict"], 0)
        s[v["claim"]][v["verdict"]] += 1
    return s


# ------------------------------------------------------------------------------------------ project adapters
def from_whiteboxx_x01(x01):
    """WHITEBOXX kernel campaign as re-run and probed by experiment X-01."""
    recs = [record(mutantId=r["mutant"], project="WHITEBOXX", candidate=x01["whiteboxxCommit"], property=r["battery"],
                   location=r["anchor"], appliedUniquely=r["anchor"] is not None, owningCheck=None,
                   owningCheckFailed=(r["rerunOutcome"] == "KILLED") if r["rerunOutcome"] else None,
                   otherChecksFailed=None, crashed=None, restored=None, reached=r["measuredReachable"])
            for r in x01["rows"]]
    claims = {r["mutant"]: {"reached": r["receiptClaimsReachable"],
                            "killed": (r["receiptOutcome"] == "KILLED") if r["receiptOutcome"] else None}
              for r in x01["rows"]}
    return recs, claims


def from_umbrella(mutation, reachability, candidate):
    """Umbrella's own campaign: the kill record and the reachability record are separate runs, cross-checked."""
    reach = {x["mutant"]: x for x in reachability["results"]}
    recs, claims = [], {}
    for m in mutation["mutants"]:
        rr = reach.get(m["mutant"], {})
        recs.append(record(mutantId=m["mutant"], project="UMBRELLA", candidate=candidate, property=m["mutant"],
                           location="%s:%s" % (rr.get("file"), rr.get("guard_line")), appliedUniquely=m["verdict"] != "INVALID",
                           owningCheck=m.get("owner"), owningCheckFailed=m["verdict"] == "KILLED",
                           otherChecksFailed=None, crashed=m["verdict"] == "CRASH", restored=True,
                           reached=(rr.get("verdict") == "REACHED") if rr else None))
        claims[m["mutant"]] = {"killed": True, "reached": True}      # Umbrella claims every mutant killed AND reached
    return recs, claims
