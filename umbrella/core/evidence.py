"""EVIDENCE OBJECTS, SCOPE, FRESHNESS AND CHAIN (Track 2 §018, §051-§054).

An evidence object proves exactly the properties in its `scope`, for as long as `validFor` allows (None = TIMELESS,
e.g. the hash of an immutable artefact). use_as() refuses scope widening and refuses anything not CURRENT (or
TIMELESS) where current evidence is needed. A consequential chain runs SOURCE -> CLAIM -> EVIDENCE -> VERIFICATION ->
[REASONING] -> HUMAN_DECISION -> EXECUTION -> RESULT, each link citing the one before it.
"""
FIELDS = ("evidenceId", "source", "type", "sha256", "generatedAt", "subject", "scope", "validFor", "chain", "verifier",
          "location", "historical")
CHAIN = ("SOURCE", "CLAIM", "EVIDENCE", "VERIFICATION", "REASONING", "HUMAN_DECISION", "EXECUTION", "RESULT")
OPTIONAL = ("REASONING",)


def freshness(ev, now):
    if ev.get("historical"):
        return "HISTORICAL"
    if not ev.get("generatedAt"):
        return "UNKNOWN"
    if ev.get("validFor") is None:
        return "TIMELESS"
    return "CURRENT" if now < ev["generatedAt"] + ev["validFor"] else "EXPIRED"


def use_as(ev, prop, now, need_current=True):
    """Every reason `ev` cannot be used to support `prop` now; empty means it can."""
    missing = [k for k in FIELDS if k not in ev]
    if missing:
        return ["MALFORMED_EVIDENCE: missing %s" % missing]
    why = []
    if prop not in ev["scope"]:                                            # §052: A is not B
        why.append("SCOPE_EXCEEDED: %s proves %s, not %s" % (ev["evidenceId"], ev["scope"], prop))
    f = freshness(ev, now)
    if need_current and f not in ("CURRENT", "TIMELESS"):                  # §053: no history presented as current
        why.append("NOT_CURRENT: %s is %s" % (ev["evidenceId"], f))
    return why


def validate_chain(links):
    """§054: the chain of a consequential action is complete, in order, and every link cites its predecessor."""
    kinds = [l.get("kind") for l in links]
    why = []
    required = [k for k in CHAIN if k not in OPTIONAL]
    for k in required:
        if k not in kinds:
            why.append("MISSING_LINK: %s" % k)
    order = [CHAIN.index(k) for k in kinds if k in CHAIN]
    if order != sorted(order) or len(set(kinds)) != len(kinds):
        why.append("OUT_OF_ORDER: %s" % kinds)
    unknown = [k for k in kinds if k not in CHAIN]
    if unknown:
        why.append("NOT_A_CHAIN_LINK: %s" % unknown)                       # e.g. a RECOMMENDATION where a decision stands
    for prev, cur in zip(links, links[1:]):
        if cur.get("refs") != prev.get("id"):
            why.append("BROKEN_REFERENCE: %s does not cite %s" % (cur.get("id"), prev.get("id")))
    return why
