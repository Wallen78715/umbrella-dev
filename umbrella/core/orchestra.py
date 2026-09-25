"""ORCHESTRA -- ROUTER != REASONER (Track 2 §010-§011, §020-§022, §072, §088-§089).

combine() assembles what sovereign systems said. It attributes every contribution, keeps every abstention, surfaces
every conflict without choosing a winner, names every missing peer, and treats agreement as metadata only. Its own
words come from a FIXED vocabulary; every other string in its output is copied verbatim from a contribution.
"""
ABSTAIN = ("UNKNOWN", "REFUSED", "UNAVAILABLE", "NO_EVIDENCE", "INSUFFICIENT_EVIDENCE", "NOT_AUTHORIZED",
           "NO_CAPABILITY", "TIMEOUT_OUTCOME_UNKNOWN", "ABSTAINED")
MISSING = {"REASONER": "REASONING_UNAVAILABLE", "VERIFIER": "VERIFICATION_UNAVAILABLE", "PRODUCT": "DOMAIN_STATE_UNAVAILABLE"}
VOCABULARY = ("UNABLE_TO_ESTABLISH", "CONFLICT", "CONTRIBUTIONS_ONLY", "NO_CONTRIBUTIONS") + tuple(MISSING.values())


def combine(contributions):
    """contributions: [{"system", "role", "state", "claim", "result", "provenance"}]. Returns an attributed packet."""
    out = {"conclusion": None, "contributions": [], "abstentions": [], "conflicts": [], "degraded": [],
           "agreement": {}, "authoredBy": "nobody: ORCHESTRA assembles, it does not conclude"}
    by_claim = {}
    for c in contributions:
        if c["state"] in ABSTAIN:
            out["abstentions"].append({"system": c["system"], "role": c["role"], "state": c["state"]})
            if c["state"] in ("UNAVAILABLE", "TIMEOUT_OUTCOME_UNKNOWN") and c["role"] in MISSING:
                out["degraded"].append(MISSING[c["role"]])
            continue
        out["contributions"].append({"system": c["system"], "role": c["role"], "state": c["state"],
                                     "claim": c["claim"], "result": c["result"], "provenance": c["provenance"]})
        by_claim.setdefault(c["claim"], []).append(c)
    for claim, cs in sorted(by_claim.items()):
        answers = sorted({repr(c["result"]) for c in cs})
        out["agreement"][claim] = {"systems": sorted(c["system"] for c in cs), "distinctAnswers": len(answers),
                                   "note": "agreement is metadata, not evidence"}
        if len(answers) > 1:                                             # §020: surface it; never pick a winner
            out["conflicts"].append({"type": "FACT_CONFLICT", "claim": claim,
                                     "positions": [{"system": c["system"], "result": c["result"], "provenance": c["provenance"]}
                                                   for c in cs], "nextAction": "HUMAN_RESOLUTION"})
    if out["conflicts"]:
        out["conclusion"] = "CONFLICT"
    elif not out["contributions"]:
        out["conclusion"] = "UNABLE_TO_ESTABLISH" if out["abstentions"] else "NO_CONTRIBUTIONS"
    else:
        out["conclusion"] = "CONTRIBUTIONS_ONLY"                         # never TRUE, SAFE or ESTABLISHED
    return out
