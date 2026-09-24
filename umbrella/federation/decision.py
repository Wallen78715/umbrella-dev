"""HUMAN DECISION OBJECT and DECISION != EXECUTION (§018, §019).

A decision exists only when the Founder's key signed it. No AI, no bridge and no UMBRELLA code path can mint one:
UMBRELLA holds the Founder's PUBLIC key only. A decision authorises; it is not an execution receipt. Execution moves
through its own states and is never VERIFIED_SUCCESS until something verifies it.
"""
import time

from .. import founder as F

DECISION_FIELDS = ("decisionId", "authority", "decision", "scope", "issuedAt", "expiresAt", "reversibility",
                   "authorityType", "contextDigest")
LIFECYCLE = ("PROPOSED", "AUTHORIZED", "EXECUTION_REQUESTED", "EXECUTED", "VERIFIED_SUCCESS", "FAILED", "UNKNOWN")
NEXT = {"PROPOSED": {"AUTHORIZED"}, "AUTHORIZED": {"EXECUTION_REQUESTED"},
        "EXECUTION_REQUESTED": {"EXECUTED", "FAILED", "UNKNOWN"}, "EXECUTED": {"VERIFIED_SUCCESS", "FAILED", "UNKNOWN"},
        "VERIFIED_SUCCESS": set(), "FAILED": set(), "UNKNOWN": set()}


class DecisionRefused(PermissionError):
    pass


def verify_decision(signed, founder_public_key, want_scope, now=None, used=None):
    """Every reason this is not a usable Founder decision for exactly `want_scope`; empty means usable."""
    now = time.time() if now is None else now
    if not isinstance(signed, dict) or "signature" not in signed or "decision" not in signed:
        return ["NOT_A_DECISION_OBJECT"]
    d = signed["decision"]
    if not isinstance(d, dict) or set(d) != set(DECISION_FIELDS):
        return ["DECISION_MALFORMED"]
    why = []
    if not F.verify_signature(founder_public_key, d, signed["signature"]):
        why.append("NOT_SIGNED_BY_THE_FOUNDER: an unsigned or AI-produced approval is not a decision")
    if d["authority"] != "FOUNDER":
        why.append("WRONG_AUTHORITY")
    if now > d["expiresAt"]:
        why.append("DECISION_EXPIRED")
    for k, v in want_scope.items():
        if d["scope"].get(k) != v:
            why.append("OUT_OF_SCOPE: %s is %r, the decision covers %r" % (k, v, d["scope"].get(k)))
    if used is not None and d["decisionId"] in used:
        why.append("DECISION_ALREADY_USED")
    return why


class Execution:
    """One action's lifecycle. Moving to AUTHORIZED requires a verified Founder decision for exactly this action."""

    def __init__(self, action_scope):
        self.scope, self.state, self.history, self.decision_id = dict(action_scope), "PROPOSED", ["PROPOSED"], None

    def advance(self, to, *, decision=None, founder_public_key=None, used=None):
        if to not in NEXT[self.state]:
            raise DecisionRefused("ILLEGAL_TRANSITION: %s -> %s" % (self.state, to))
        if to == "AUTHORIZED":
            why = verify_decision(decision, founder_public_key, self.scope, used=used)
            if why:
                raise DecisionRefused("; ".join(why))
            self.decision_id = decision["decision"]["decisionId"]
            if used is not None:
                used.add(self.decision_id)
        self.state = to
        self.history.append(to)
        return self.state
