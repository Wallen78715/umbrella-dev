"""HUMAN APPROVAL AND THE FOUNDER CONTROL PLANE (Track 2 §014-§015, §036, §055-§058).

No model may synthesize approval: a response counts only if it is HUMAN_ENTERED and carried by a VERIFIED Founder
decision whose scope names exactly this packet and this response; a decision is spent once. A recommendation is never
a decision. An irreversible command needs two DISTINCT verified confirmations. Health is derived from what the kernel
actually observed -- no traffic is UNKNOWN, never healthy. Everything here is read-only inspection or explicit input.
"""
import time

from .. import founder_keys

PACKET = ("packetId", "missionId", "stepId", "requestedAction", "requestingSystem", "why", "evidence", "consequences",
          "reversible", "expiresAt", "alternatives")
RESPONSES = ("APPROVE", "REJECT", "MODIFY", "DEFER")
ORIGINS = ("HUMAN_ENTERED", "AI_SUGGESTION", "IMPORTED_PROSE", "SIMULATED")


class ControlRefused(ValueError):
    pass


def validate_packet(p, now=None):
    now = time.time() if now is None else now
    errs = ["MISSING: %s" % k for k in PACKET if k not in p]
    if errs:
        return errs
    if not isinstance(p["reversible"], bool):
        errs.append("REVERSIBLE_MUST_BE_EXPLICIT")
    if not p["consequences"] or not p["why"]:
        errs.append("CONSEQUENCES_AND_REASON_REQUIRED")
    if not isinstance(p["evidence"], list) or not isinstance(p["alternatives"], list):
        errs.append("EVIDENCE_AND_ALTERNATIVES_ARE_LISTS")
    if p["expiresAt"] <= now:
        errs.append("PACKET_EXPIRED")
    return errs


class Approvals:
    def __init__(self, key_registry):
        self.registry, self.spent, self.resolved = key_registry, set(), {}

    def respond(self, packet, response, now=None):
        """response = {"origin", "kind", "modification", "decision"}. Returns the outcome or raises ControlRefused."""
        now = time.time() if now is None else now
        errs = validate_packet(packet, now)
        if errs:
            raise ControlRefused("; ".join(errs))
        if response.get("origin") != "HUMAN_ENTERED":                          # §057: no synthetic Founder input
            raise ControlRefused("NOT_HUMAN: %s cannot approve" % response.get("origin"))
        if response.get("kind") not in RESPONSES:
            raise ControlRefused("UNDECLARED_RESPONSE")
        d = response.get("decision") or {}
        did = (d.get("decision") or {}).get("decisionId")
        if did in self.spent:
            raise ControlRefused("DECISION_REPLAYED: %s was already used" % did)
        scope = {"packetId": packet["packetId"], "response": response["kind"]}
        if response["kind"] == "MODIFY":
            scope["modification"] = response.get("modification")
        why = founder_keys.verify(self.registry, d, scope, now=now)
        if why:
            raise ControlRefused("UNVERIFIED: " + ", ".join(why))
        self.spent.add(did)
        outcome = {"APPROVE": "APPROVED", "REJECT": "REJECTED", "MODIFY": "MODIFIED", "DEFER": "DEFERRED"}[response["kind"]]
        self.resolved[packet["packetId"]] = {"outcome": outcome, "decisionId": did, "modification": response.get("modification")}
        return self.resolved[packet["packetId"]]


def recommendation(rec_id, system, recommends, basis, uncertainty, alternatives, evidence_refs):
    return {"recommendationId": rec_id, "system": system, "recommends": recommends, "basis": basis,
            "uncertainty": uncertainty, "alternatives": list(alternatives), "evidenceRefs": list(evidence_refs)}


def decide(question, options, recommendations, resolved):
    """§055/§056: the decision records the human outcome; recommendations stay attached as advice, never as the decider."""
    if not isinstance(resolved, dict) or "recommendationId" in resolved or "decisionId" not in resolved:
        raise ControlRefused("A_RECOMMENDATION_IS_NOT_A_DECISION")
    return {"question": question, "options": list(options), "recommendations": [r["recommendationId"] for r in recommendations],
            "decider": "FOUNDER", "decisionId": resolved["decisionId"], "outcome": resolved["outcome"],
            "modification": resolved.get("modification")}      # exactly what the human said; nothing inferred


class Command:
    """§058: an exact, scoped, expiring Founder command; an irreversible one needs two distinct verified confirmations."""
    def __init__(self, command_id, action, scope, systems, irreversible, expires_at):
        self.id, self.action, self.scope, self.systems = command_id, action, scope, list(systems)
        self.irreversible, self.expires_at, self.confirmations = irreversible, expires_at, []

    def confirm(self, decision, registry, now=None):
        why = founder_keys.verify(registry, decision, {"commandId": self.id, "action": self.action}, now=now)
        if why:
            raise ControlRefused("UNVERIFIED: " + ", ".join(why))
        did = decision["decision"]["decisionId"]
        if did not in self.confirmations:
            self.confirmations.append(did)

    def executable(self, now=None):
        now = time.time() if now is None else now
        if now >= self.expires_at:
            return False, "COMMAND_EXPIRED"
        needed = 2 if self.irreversible else 1
        if len(set(self.confirmations)) < needed:
            return False, "NEEDS_%d_DISTINCT_CONFIRMATIONS (have %d)" % (needed, len(set(self.confirmations)))
        return True, "CONFIRMED"


def health(kernel):
    """§036: per peer, derived from the kernel's own trace. No observation means UNKNOWN."""
    out = {}
    names = set(kernel.peers) | {t["to"] for t in kernel.trace if t.get("to")}
    for sid in sorted(n for n in names if n):
        events = [t for t in kernel.trace if t["to"] == sid]
        ok = [t for t in events if t["state"] == "RESULT"]
        bad = [t for t in events if t["state"] in ("UNAVAILABLE", "TIMEOUT_OUTCOME_UNKNOWN")]
        out[sid] = {"connected": sid in kernel.peers,
                    "availability": ("DISCONNECTED" if sid not in kernel.peers else
                                     "UNKNOWN" if not ok and not bad else
                                     "FAILING" if bad and (not ok or events.index(bad[-1]) > events.index(ok[-1])) else "RESPONDING"),
                    "successes": len(ok), "failures": len(bad), "lastState": events[-1]["state"] if events else None,
                    "circuit": kernel.breakers[sid].state if sid in getattr(kernel, "breakers", {}) else "NO_TRAFFIC",
                    "lastFailure": bad[-1]["reason"] if bad else None}
    return out
