"""POLICY COMPILER (Track 2 §093): the constitution as machine-readable policy, compiled into EXACT authority grants and
a mission guard -- MIND advises, WHITEBOXX verifies, Captain presents, a product mutates only itself, a human approves
every irreversible step. A policy that exceeds a role's ceiling is REJECTED at compile time, never half-applied."""
import hashlib
import json

from . import authority as A

CEILINGS = {"REASONER": ("advise", "answer"), "VERIFIER": ("verify", "answer"), "COMMUNICATOR": ("answer",),
            "PRODUCT": ("answer", "mutate"), "ORCHESTRATOR": ("ask",)}


class PolicyRejected(ValueError):
    pass


def compile_policy(policy):
    roles, grants, errors = policy.get("roles", {}), [], []
    for i, r in enumerate(policy.get("rules", [])):
        sysid, action = r.get("system"), r.get("action")
        role = roles.get(sysid)
        where = "rule %d (%s %s)" % (i, sysid, action)
        if role not in CEILINGS:
            errors.append("UNKNOWN_ROLE: %s has no declared role" % where)
            continue
        if action not in CEILINGS[role]:
            errors.append("EXCEEDS_CEILING: %s -- a %s may only %s" % (where, role, "/".join(CEILINGS[role])))
        if "*" in (r.get("target"), r.get("capability"), r.get("purpose")) or not all(r.get(k) for k in ("target", "capability", "purpose")):
            errors.append("NOT_EXACT: %s names no wildcard and every field" % where)
        if action == "mutate" and r.get("target") != sysid:
            errors.append("FOREIGN_MUTATION: %s -- a product mutates only itself" % where)
        grants.append({"principal": sysid, "action": action, "target": r.get("target"), "capability": r.get("capability"),
                       "purpose": r.get("purpose")})
    for c in policy.get("callers", []):
        if roles.get(c.get("principal")) != "ORCHESTRATOR" and c.get("principal") != "FOUNDER":
            errors.append("NOT_A_CALLER: %s" % c.get("principal"))
            continue
        for t in c.get("mayAsk", []):
            grants.append({"principal": c["principal"], "action": "ask", "target": t["target"], "capability": t["capability"],
                           "purpose": t["purpose"]})
    if errors:
        raise PolicyRejected("; ".join(errors))
    grants = sorted(grants, key=lambda g: tuple(g[k] for k in A.FIELDS))
    A.Authority(grants)                                                   # the engine's own checks run too
    return {"grants": grants, "irreversibleNeedsHuman": bool(policy.get("irreversibleNeedsHuman", True)),
            "digest": hashlib.sha256(json.dumps(grants, sort_keys=True).encode()).hexdigest()}


def mission_problems(defn, compiled):
    """The policy's mission guard: with irreversibleNeedsHuman, every consequential step must carry a human approval."""
    if not compiled["irreversibleNeedsHuman"]:
        return []
    return ["NEEDS_HUMAN_APPROVAL: consequential step %s" % s["id"] for s in defn["steps"]
            if s.get("consequential") and not s.get("approval")]
