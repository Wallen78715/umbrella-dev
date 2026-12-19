"""CAPABILITY CALCULUS (Frontier 2, §011-§013). A grant is a tuple, not a flag:
WHO may do WHAT to WHICH RESOURCE for WHICH PURPOSE under WHICH CONDITIONS until WHEN with WHICH SIDE EFFECTS and WHAT
DELEGATION RIGHTS. Authority is NON-TRANSITIVE: A->B and B->C never yield A->C; only an explicit delegation within the
parent's depth, scope, purpose and lifetime creates a derived grant, and revoking the parent revokes every derivative.
Time is first-class: a verdict carries the temporal state of the grant it rests on, and nothing is cached."""
import hashlib
import json

from ..vocabulary import normalize                                           # ONE vocabulary (§154): 'mutate' IS 'write' here too

HUMAN_PRINCIPALS = ("FOUNDER",)                                             # only a human may hold 'authorize' (differential F3)
TEMPORAL = ("VALID_NOW", "VALID_DURING_MISSION", "VALID_UNTIL_DECISION", "EXPIRED", "REVOKED", "SUPERSEDED", "NOT_YET_VALID")
SIDE_EFFECTS = ("NONE", "LOCAL_STATE", "PRODUCT_STATE", "EXTERNAL")


def _gid(d):
    return "G-" + hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


class Grant:
    def __init__(self, who, action, resource, purposes, conditions=None, not_before=0.0, until=None, side_effects="NONE",
                 delegable_depth=0, issued_by="FOUNDER", mission=None, decision=None, parent=None):
        assert side_effects in SIDE_EFFECTS
        action = normalize(action)                                           # Grand Discovery 8: the calculus had not applied the shared vocabulary
        if action == "authorize" and who not in HUMAN_PRINCIPALS:
            raise ValueError("only a human may hold 'authorize'; %s is not a human principal" % who)
        self.who, self.action, self.resource = who, action, resource
        self.purposes = tuple(sorted(purposes))
        self.conditions = dict(conditions or {})
        self.not_before, self.until = float(not_before), (None if until is None else float(until))
        self.side_effects, self.delegable_depth = side_effects, int(delegable_depth)
        self.issued_by, self.mission, self.decision, self.parent = issued_by, mission, decision, parent
        self.revoked, self.superseded_by = False, None
        self.id = _gid(self.tuple())

    def tuple(self):
        return {"who": self.who, "action": self.action, "resource": self.resource, "purposes": list(self.purposes), "conditions": self.conditions,
                "notBefore": self.not_before, "until": self.until, "sideEffects": self.side_effects, "delegableDepth": self.delegable_depth,
                "issuedBy": self.issued_by, "mission": self.mission, "decision": self.decision, "parent": self.parent}

    def temporal(self, now, missions=None, decisions=None):
        if self.revoked:
            return "REVOKED"
        if self.superseded_by:
            return "SUPERSEDED"
        if now < self.not_before:
            return "NOT_YET_VALID"
        if self.until is not None and now >= self.until:
            return "EXPIRED"
        if self.mission is not None:
            return "VALID_DURING_MISSION" if (missions or {}).get(self.mission) in ("AUTHORIZED", "RUNNING") else "EXPIRED"
        if self.decision is not None:
            return "VALID_UNTIL_DECISION" if (decisions or {}).get(self.decision) == "CURRENT" else "EXPIRED"
        return "VALID_NOW"


class Authority:
    """Direct grants only. permits() never walks a chain of holders: that is what makes authority non-transitive."""

    def __init__(self):
        self.grants = {}

    def issue(self, grant):
        self.grants[grant.id] = grant
        return grant

    def delegate(self, parent_id, to, purposes=None, until=None, depth=None, now=0.0):
        """A derived grant: same action and resource, purposes a subset, lifetime no longer, depth strictly less."""
        p = self.grants.get(parent_id)
        if p is None or p.revoked or p.superseded_by:
            raise PermissionError("DELEGATION_REFUSED: parent grant missing, revoked or superseded")
        if p.delegable_depth <= 0:
            raise PermissionError("DELEGATION_REFUSED: depth exhausted")
        purposes = tuple(purposes) if purposes else p.purposes
        if not set(purposes) <= set(p.purposes):
            raise PermissionError("DELEGATION_REFUSED: purpose widened")
        if until is None:
            until = p.until
        elif p.until is not None and until > p.until:
            raise PermissionError("DELEGATION_REFUSED: lifetime extended beyond the parent")
        child_depth = p.delegable_depth - 1 if depth is None else min(depth, p.delegable_depth - 1)
        g = Grant(to, p.action, p.resource, purposes, p.conditions, max(p.not_before, now), until, p.side_effects, child_depth,
                  issued_by=p.who, mission=p.mission, decision=p.decision, parent=p.id)
        return self.issue(g)

    def revoke(self, grant_id):
        """Revocation cascades to every derived grant."""
        g = self.grants.get(grant_id)
        if g is None:
            return 0
        g.revoked = True
        n = 1
        for child in [x for x in self.grants.values() if x.parent == grant_id]:
            n += self.revoke(child.id)
        return n

    def supersede(self, old_id, new_grant):
        self.grants[old_id].superseded_by = new_grant.id
        return self.issue(new_grant)

    def permits(self, who, action, resource, purpose, now, context=None, missions=None, decisions=None):
        """A fresh verdict every time (no cache). The verdict names the grant it rests on and its temporal state."""
        context = context or {}
        action = normalize(action)
        why = []
        for g in self.grants.values():
            if g.who != who or g.action != action or g.resource != resource:
                continue
            t = g.temporal(now, missions, decisions)
            if t not in ("VALID_NOW", "VALID_DURING_MISSION", "VALID_UNTIL_DECISION"):
                why.append("%s: %s" % (g.id, t))
                continue
            if purpose not in g.purposes:
                why.append("%s: PURPOSE_NOT_PERMITTED (%s)" % (g.id, purpose))
                continue
            unmet = [k for k, v in g.conditions.items() if context.get(k) != v]
            if unmet:
                why.append("%s: CONDITION_UNMET (%s)" % (g.id, ", ".join(unmet)))
                continue
            return {"permitted": True, "grant": g.id, "temporal": t, "sideEffects": g.side_effects, "why": "direct grant"}
        return {"permitted": False, "grant": None, "temporal": None, "why": why or ["NO_DIRECT_GRANT for %s %s %s" % (who, action, resource)]}
