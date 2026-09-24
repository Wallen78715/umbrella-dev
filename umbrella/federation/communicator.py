"""COMMUNICATOR CONTRACT -- the Captain Commander ROLE, without Captain Commander (§010, §017, §081-§083).

A communicator explains a decision packet; it originates no truth. Its explanation is structured: every statement
names what it is about, carries EXACTLY the state the packet holds for that item, and uses a phrase approved for that
state. So "possibly" cannot become "probably", an unverified claim cannot be called verified, a warning cannot be
dropped, and a recommendation cannot be presented as a decision -- each is a mechanical violation, not a style issue.
"""
PHRASES = {
    ("mind", "ADVISORY"): ("MIND suggests", "MIND's recommendation is"),
    ("mind", "INFERRED"): ("MIND infers",),
    ("mind", "DERIVED"): ("Derived from recorded evidence:",),
    ("mind", "COUNTERFACTUAL"): ("Hypothetically,",),
    ("mind", "UNKNOWN"): ("MIND does not know",),
    ("mind", "UNAVAILABLE"): ("The reasoning layer is unavailable right now.",),
    ("verification", "VERIFIED"): ("WHITEBOXX verified the provenance and currentness of this answer.",),
    ("verification", "STALE"): ("WHITEBOXX verified this earlier, but that verification is no longer current.",),
    ("verification", "FAILED"): ("WHITEBOXX could not verify where this answer came from.",),
    ("verification", "INSUFFICIENT_EVIDENCE"): ("There is not enough evidence to verify this answer.",),
    ("verification", "UNKNOWN"): ("Verification is unavailable for this answer.",),
    ("verification", "TIMEOUT"): ("Verification did not finish in time; nothing was verified.",),
    ("verification", "MALFORMED"): ("The claim could not be checked; nothing was verified.",),
    ("verification", "UNAVAILABLE"): ("Verification is unavailable: WHITEBOXX could not be reached.",),
    ("unknown", "UNKNOWN"): ("It is not known:",),
    ("record", "VERIFIED"): ("This record was verified and used.",),
    ("record", "FAILED"): ("This record failed verification and was not used.",),
    ("record", "STALE"): ("This record was too old to be used.",),
    ("record", "INSUFFICIENT_EVIDENCE"): ("This record could not be verified and was not used.",),
    ("status", "RECOMMENDATION"): ("This is a recommendation, not a decision.",),
    ("status", "NOT_VERIFIED"): ("This is not verified; treat it as a recommendation only.",),
    ("status", "UNVERIFIED_ADVISORY"): ("Verification is unavailable; this is unverified advice, not a decision.",),
    ("status", "DECIDED"): ("The Founder has decided.",),
}


def packet_items(packet):
    """What a packet allows an explanation to talk about, with the exact state of each."""
    items = {"mind": packet["mind"]["state"], "status": packet["status"]}
    if packet.get("verification") is not None:
        items["verification"] = packet["verification"]["state"]
    for i, _ in enumerate(packet.get("unknowns", [])):
        items["unknown:%d" % i] = "UNKNOWN"
    for i, r in enumerate(packet.get("records", [])):
        items["record:%d" % i] = r["state"]
    return items


def validate_explanation(packet, explanation, allowed_communicators):
    """Every way this explanation says more, less or other than the packet. Empty list means faithful."""
    v = []
    if not isinstance(explanation, dict) or not isinstance(explanation.get("statements"), list):
        return ["EXPLANATION_MALFORMED"]
    if explanation.get("communicator") not in allowed_communicators:
        v.append("IMPERSONATION: %r is not a registered communicator" % explanation.get("communicator"))
    items, covered = packet_items(packet), set()
    for s in explanation["statements"]:
        about, state, phrase = s.get("about"), s.get("state"), s.get("phrase")
        if about not in items:
            v.append("UNDECLARED_ITEM: %r is not in the packet" % about)
            continue
        if state != items[about]:
            v.append("STATE_CHANGED: %s is %s in the packet, the explanation says %s" % (about, items[about], state))
        kind = about.split(":")[0]
        if phrase not in PHRASES.get((kind, state), ()):
            v.append("PHRASE_NOT_APPROVED: %r is not an approved way to state %s %s" % (phrase, kind, state))
        covered.add(about)
    for must in [k for k in items if k.startswith(("unknown:", "record:"))] + ["status"] + \
            (["verification"] if "verification" in items else []):
        if must not in covered:
            v.append("OMITTED: %s must be explained" % must)
    return v
