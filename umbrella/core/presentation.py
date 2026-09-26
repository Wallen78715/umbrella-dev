"""WHAT MAY BE SAID (Track 2 §019, §072): a presentation of an ORCHESTRA packet is built ONLY from fixed phrases tied
to the packet's states, names every degradation, and never uses an absolute the packet does not support. This is the
contract Captain's voice will be held to once it is connected; today Captain's voice is NOT connected."""
PHRASES = {
    "UNABLE_TO_ESTABLISH": "This could not be established.",
    "CONFLICT": "The systems disagree; a human must resolve it.",
    "CONTRIBUTIONS_ONLY": "Here is what each system said; nothing more is concluded.",
    "NO_CONTRIBUTIONS": "No system answered.",
    "VERIFICATION_UNAVAILABLE": "Verification is unavailable, so nothing here is verified.",
    "REASONING_UNAVAILABLE": "Reasoning is unavailable.",
    "DOMAIN_STATE_UNAVAILABLE": "The product's own state is unavailable.",
}
FORBIDDEN = ("secure", "safe", "guaranteed", "all clear", "everything is fine", "verified")


def present(packet):
    lines = [PHRASES[packet["conclusion"]]] + [PHRASES[d] for d in packet["degraded"]]
    lines += ["%s (%s) said: %s" % (c["system"], c["state"], c["result"]) for c in packet["contributions"]]
    lines += ["%s abstained: %s" % (a["system"], a["state"]) for a in packet["abstentions"]]
    return "\n".join(lines)


def check(packet, text):
    """Every way `text` says more or less than `packet` allows. Empty means it may be said."""
    low, why = text.lower(), []
    for d in packet["degraded"]:
        if PHRASES[d] not in text:
            why.append("DEGRADATION_NOT_STATED: %s" % d)
    own = low
    for c in packet["contributions"]:
        own = own.replace(str(c["result"]).lower(), "")                      # words quoted from a system are theirs
    own = own.replace(PHRASES["VERIFICATION_UNAVAILABLE"].lower(), "")
    for w in FORBIDDEN:
        if w in own:
            why.append("UNSUPPORTED_ABSOLUTE: %r" % w)
    return why
