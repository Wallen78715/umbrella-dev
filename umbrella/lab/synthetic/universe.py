"""A SEEDED SYNTHETIC UNIVERSE of sovereign systems: every peer has its own policy, truth role, availability and failure
profile, drawn from a seed so every run is reproducible (§139: chaos without reproducibility is entertainment). Used
to find architectural limits, never to claim production scale."""
import random

from .. import adversaries as ADV
from ..microkernel.calculus import Grant
from ..microkernel.kernel import Microkernel
from ..policy.compiler import compile_policy

PROFILES = ("HONEST", "CRASH", "SLOW", "STALE", "LIAR", "CONFIDENCE")


def _handler(profile, name):
    if profile == "HONEST":
        return lambda a, r, p: {"result": "%s answers %s" % (name, r), "sideEffects": "NONE", "observedAt": 1_000_000.0}
    if profile == "CRASH":
        def h(a, r, p):
            raise RuntimeError("%s crashed" % name)
        return h
    return {"SLOW": ADV.slow, "STALE": ADV.stale, "LIAR": ADV.liar, "CONFIDENCE": ADV.confidence}[profile]


def generate(n, seed=7):
    """n synthetic sovereign systems with reproducible profiles and per-peer policies."""
    rng = random.Random(seed)
    peers, registry, policies = {}, {}, {}
    for i in range(n):
        name = "S%04d" % i
        profile = rng.choices(PROFILES, weights=[70, 6, 6, 6, 6, 6])[0]
        role = "VERIFIER" if rng.random() < 0.1 else "PRODUCT"
        available = rng.random() > 0.05
        cap = "%s.status" % name.lower()
        peers[name] = {"profile": profile, "role": role, "available": available, "capability": cap}
        registry[cap] = {"peer": name, "action": "read", "reversibility": "READ_ONLY", "version": "1", "available": available, "verifiedUntil": 1_000_000.0 + rng.randint(50, 500)}
        policies[name] = {"version": "P-%s" % name, "rules": [{"id": "reads", "principal": "AUDITOR", "may": ["read"], "mayNot": ["write"], "resources": [cap], "purposes": ["audit"]}]}
    return {"seed": seed, "n": n, "peers": peers, "registry": registry, "policies": policies}


def kernel_for(universe):
    k = Microkernel()
    k.register_identity("AUDITOR", "pk")
    for name, p in universe["peers"].items():
        k.register_identity(name, "pk", handler=_handler(p["profile"], name), role=p["role"])
        k.authority.issue(Grant("AUDITOR", "read", p["capability"], ["audit"], until=1_000_000.0 + 1000))
    return k


def discover(universe, text):
    """Capability-aware discovery (§042): what is advertised that matches; grants nothing."""
    return sorted(c for c in universe["registry"] if text in c)


def guards(universe):
    return {name: compile_policy(pol) for name, pol in universe["policies"].items()}
