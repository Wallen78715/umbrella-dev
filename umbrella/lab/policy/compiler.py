"""POLICY-AS-CODE. A policy is data: a version and rules over (principal, actions, resources, purposes, until) with
MAY and MAY_NOT. compile() turns it into an executable Guard: deny by default; a MAY_NOT (anti-capability) outranks any
MAY; every verdict names the rule, the policy version AND the policy digest, so a policy edited under the same version
number is detected (POLICY_VERSION_REUSED). diff() shows what changed between two versions in authority terms."""
import hashlib
import json

from ..vocabulary import ACTIONS, normalize   # one vocabulary for every lab (§154)


def digest(policy):
    return "sha256:" + hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _norm(policy):
    assert isinstance(policy.get("version"), str) and policy["version"]
    rules = []
    for i, r in enumerate(policy.get("rules", [])):
        for a in r.get("may", []) + r.get("mayNot", []):
            assert normalize(a) in ACTIONS, "undeclared action %r" % a
        if "authorize" in r.get("may", []) and r.get("principal") != "FOUNDER":
            raise ValueError("only a human may be granted 'authorize' (rule %d)" % i)
        rules.append({"id": r.get("id", "rule-%d" % i), "principal": r["principal"], "may": {normalize(a) for a in r.get("may", [])}, "mayNot": {normalize(a) for a in r.get("mayNot", [])},
                      "resources": set(r.get("resources", [])), "purposes": set(r.get("purposes", [])), "until": r.get("until")})
    return rules


class Guard:
    def __init__(self, policy):
        self.version, self.digest, self.rules = policy["version"], digest(policy), _norm(policy)

    def check(self, principal, action, resource, purpose, now, presented_version=None):
        action = normalize(action)
        base = {"policyVersion": self.version, "policyDigest": self.digest}
        if presented_version is not None and presented_version != self.version:
            return dict(base, verdict="DENY", why="POLICY_VERSION_MISMATCH: request under %s, in force %s" % (presented_version, self.version))
        mine = [r for r in self.rules if r["principal"] == principal and (not r["resources"] or resource in r["resources"])]
        for r in mine:                                                        # prohibitions first: an anti-capability outranks every permission
            if action in r["mayNot"]:
                return dict(base, verdict="DENY", why="MAY_NOT: %s forbids %s %s" % (r["id"], principal, action), rule=r["id"])
        for r in mine:
            if action in r["may"] and (not r["purposes"] or purpose in r["purposes"]) and (r["until"] is None or now < r["until"]):
                return dict(base, verdict="ALLOW", why="MAY: %s permits %s %s on %s for %s" % (r["id"], principal, action, resource, purpose), rule=r["id"])
        return dict(base, verdict="DENY", why="DEFAULT_DENY: no rule of %s permits %s %s on %s for %s" % (self.version, principal, action, resource, purpose))


def compile_policy(policy):
    return Guard(policy)


def check_version_binding(known, policy):
    """A policy version must bind one digest: the same version with different bytes is POLICY_VERSION_REUSED."""
    d = digest(policy)
    if policy["version"] in known and known[policy["version"]] != d:
        return {"ok": False, "why": "POLICY_VERSION_REUSED: %s was %s, now %s" % (policy["version"], known[policy["version"]], d)}
    return {"ok": True, "digest": d}


def diff(a, b):
    """What changed between policy a and policy b, in authority terms."""
    def grants(p):
        out = set()
        for r in _norm(p):
            for act in r["may"]:
                out.add((r["principal"], act, tuple(sorted(r["resources"])) or ("*",), tuple(sorted(r["purposes"])) or ("*",), r["until"]))
        return out
    def denials(p):
        return {(r["principal"], act) for r in _norm(p) for act in r["mayNot"]}
    ga, gb, da, db = grants(a), grants(b), denials(a), denials(b)
    widened, narrowed = [], []
    for (pr, act, res, pur, until) in gb - ga:
        for (pr2, act2, res2, pur2, until2) in ga:
            if (pr, act) == (pr2, act2):
                if (res == ("*",) and res2 != ("*",)) or (pur == ("*",) and pur2 != ("*",)) or (until is None and until2 is not None) or (until and until2 and until > until2):
                    widened.append({"principal": pr, "action": act, "from": [list(res2), list(pur2), until2], "to": [list(res), list(pur), until]})
                elif (res2 == ("*",) and res != ("*",)) or (pur2 == ("*",) and pur != ("*",)) or (until and until2 and until < until2):
                    narrowed.append({"principal": pr, "action": act, "from": [list(res2), list(pur2), until2], "to": [list(res), list(pur), until]})
    return {"from": a["version"], "to": b["version"], "newAuthority": [list(x) for x in sorted(gb - ga, key=str)], "removedAuthority": [list(x) for x in sorted(ga - gb, key=str)],
            "widenedScope": widened, "narrowedScope": narrowed, "newProhibitions": sorted(db - da), "liftedProhibitions": sorted(da - db),
            "expiredExceptions": [list(x) for x in sorted(ga - gb, key=str) if x[4] is not None]}
