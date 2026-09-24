"""FEDERATION TRUTH LAW -- two axes that never mix.

CLAIM STATES say what a piece of content IS. VERIFICATION STATES say what WHITEBOXX found about its provenance,
integrity and currentness. A verification is always an attachment beside a claim; it never rewrites the claim's
state. So MIND's ADVISORY stays ADVISORY after WHITEBOXX verifies its provenance: "ADVISORY + VERIFIED provenance",
never "VERIFIED" (directive §007). Every rule here is enforced by code and owned by a test.
"""
CLAIM_STATES = ("CANON", "FOUNDER_DECISION", "OBSERVED", "USER_STATED", "DERIVED", "INFERRED", "ADVISORY",
                "COUNTERFACTUAL", "SIMULATED", "UNKNOWN", "UNAVAILABLE", "BLOCKED_EXTERNAL")
VERIFICATION_STATES = ("VERIFIED", "FAILED", "UNKNOWN", "INSUFFICIENT_EVIDENCE", "STALE", "UNAUTHORIZED",
                       "MALFORMED", "TIMEOUT", "UNAVAILABLE")
AUTHORITY_STATES = ("CANON", "FOUNDER_DECISION")     # produced only by a signed human decision, never derived
ABSENT = ("UNKNOWN", "UNAVAILABLE", "BLOCKED_EXTERNAL")
# epistemic strength of CONTENT. Higher is stronger. Authority states are a separate axis and are not on this ladder.
STRENGTH = {"OBSERVED": 5, "USER_STATED": 4, "DERIVED": 3, "INFERRED": 2, "ADVISORY": 1, "COUNTERFACTUAL": 0,
            "SIMULATED": 0, "UNKNOWN": -1, "UNAVAILABLE": -1, "BLOCKED_EXTERNAL": -1}

# ROLE CEILINGS: which claim states each role may originate (§006). A role outside this table originates nothing.
MAY_EMIT = {
    "MIND": frozenset({"ADVISORY", "DERIVED", "INFERRED", "COUNTERFACTUAL", "SIMULATED", "UNKNOWN"}),
    "PRODUCT": frozenset({"OBSERVED", "USER_STATED", "UNKNOWN"}),
    "FOUNDER": frozenset({"FOUNDER_DECISION", "CANON"}),
    "UMBRELLA": frozenset({"UNAVAILABLE", "BLOCKED_EXTERNAL"}),     # routing facts only, never content
    "WHITEBOXX": frozenset(),                                        # verifies; originates no content
    "COMMUNICATOR": frozenset(),                                     # presents; originates no content
}
MAY_VERIFY = {"WHITEBOXX": frozenset(VERIFICATION_STATES)}          # nobody else may attach a verification

# TRANSFORMATION CEILINGS (§084): the strongest state a transformation may produce, whatever its inputs.
TRANSFORM_CEILING = {"model_inference": "INFERRED", "recommendation": "ADVISORY", "summary": "DERIVED",
                     "counterfactual": "COUNTERFACTUAL", "simulation": "SIMULATED"}


class TruthViolation(ValueError):
    pass


def may_emit(role, state):
    return state in MAY_EMIT.get(role, frozenset())


def check_emit(role, state):
    if not may_emit(role, state):
        raise TruthViolation("%s may not originate a %s claim" % (role, state))
    return state


def derive(input_states, transformation):
    """The state of content derived from inputs. Never stronger than the weakest input, never above the
    transformation's ceiling, never an authority state, and ABSENT if any input is absent (§062: absence of
    evidence is not evidence of absence -- it propagates)."""
    if transformation not in TRANSFORM_CEILING:
        raise TruthViolation("undeclared transformation %r" % transformation)
    if not input_states:
        return "UNKNOWN"
    if any(s in ABSENT for s in input_states):
        return "UNKNOWN"
    content = [("OBSERVED" if s in AUTHORITY_STATES else s) for s in input_states]   # authority is not evidence
    weakest = min(content, key=lambda s: STRENGTH[s])
    cap = TRANSFORM_CEILING[transformation]
    return weakest if STRENGTH[weakest] <= STRENGTH[cap] else cap


FRESHNESS = ("FRESH", "AGING", "STALE", "UNKNOWN_TIMESTAMP", "QUARANTINED_FUTURE")
FUTURE_SKEW = 5.0


def freshness(asserted_at, valid_for, now):
    """§015: stale verified evidence stays HISTORICALLY verified; it never becomes CURRENTLY verified."""
    if not isinstance(asserted_at, (int, float)) or isinstance(asserted_at, bool) or not valid_for:
        return "UNKNOWN_TIMESTAMP"
    if asserted_at > now + FUTURE_SKEW:
        return "QUARANTINED_FUTURE"
    age = now - asserted_at
    return "FRESH" if age <= valid_for / 2 else "AGING" if age <= valid_for else "STALE"


def verification_from_kernel(verdict):
    """Map WHITEBOXX's kernel verdict onto the federation verification axis -- never upward."""
    if verdict is None:
        return "UNKNOWN"
    if verdict.get("verdict") == "REFUSED":
        why = " ".join(verdict.get("why", []))
        return "FAILED" if "CARRIER_SIGNATURE_INVALID" in why else "MALFORMED"
    return {"CURRENT": "VERIFIED", "EXPIRED": "STALE", "UNKNOWN": "INSUFFICIENT_EVIDENCE",
            "STALE": "STALE"}.get(verdict.get("currentness"), "UNKNOWN")
