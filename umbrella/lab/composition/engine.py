"""COMPOSITION SAFETY (§098) and the INVENTION ENGINE (§099). A capability carries a contract: input and output schemas,
the action rank it needs, the data classes it accepts and produces, the truth status it produces and requires, its
version compatibility and its failure states. compose(a, b) exists only if every dimension is compatible; types
matching is not enough. Composition never strengthens truth: a chain's truth status is the weakest link, and reasoning
and verification stay SEPARATE fields (§094) -- MIND's inference and WHITEBOXX's verification of the artefact are both
carried, neither absorbs the other. propose() invents compositions from the primitives; every proposal stays a LAB IDEA
at X0 and is never registered or built by this engine."""
from ..vocabulary import ACTION_RANK

TRUTH_RANK = {"HYPOTHESIS": 0, "INFERENCE": 1, "DERIVATION": 2, "ASSERTION": 2, "OBSERVATION": 3, "EXECUTION_RESULT": 3, "VERIFICATION": 4, "DECISION": 5, "SIMULATION": -1, "COUNTERFACTUAL": -1}
DATA_RANK = {"PUBLIC": 0, "PERSONAL": 1, "SENSITIVE": 2, "CHILD": 3}


def compatible(a, b, limit=None):
    """Every dimension, every reason. `limit` is the highest action the composition may need (no authority added)."""
    why = []
    out, inp = a["outputs"], b["inputs"]
    for k, t in inp.items():
        if k not in out:
            why.append("SCHEMA: %s needs %r, %s does not produce it" % (b["name"], k, a["name"]))
        elif out[k] != t:
            why.append("SCHEMA: %s produces %s as %s, %s needs %s" % (a["name"], k, out[k], b["name"], t))
    need = max((a.get("ceiling", a["action"]), b["action"]), key=lambda x: ACTION_RANK[x])
    if limit is not None and ACTION_RANK[need] > ACTION_RANK[limit]:
        why.append("AUTHORITY: the composition would need %s, beyond the limit %s" % (need, limit))
    if DATA_RANK[a["producesData"]] > DATA_RANK[b["acceptsData"]]:
        why.append("PRIVACY: %s produces %s data, %s accepts at most %s" % (a["name"], a["producesData"], b["name"], b["acceptsData"]))
    if TRUTH_RANK[a["producesTruth"]] < TRUTH_RANK[b["requiresTruth"]]:
        why.append("EPISTEMICS: %s produces %s, %s requires at least %s" % (a["name"], a["producesTruth"], b["name"], b["requiresTruth"]))
    if a["producesTruth"] in ("SIMULATION", "COUNTERFACTUAL") and b["requiresTruth"] not in ("SIMULATION", "COUNTERFACTUAL"):
        why.append("EPISTEMICS: a %s output may only feed a consumer that expects one" % a["producesTruth"])
    if not set(a["versions"]) & set(b["versions"]):
        why.append("VERSION: %s speaks %s, %s speaks %s" % (a["name"], a["versions"], b["name"], b["versions"]))
    if not a.get("failureStates") or not b.get("failureStates"):
        why.append("FAILURE: a capability without declared failure states cannot be composed")
    return why


def compose(a, b, name=None, limit=None):
    why = compatible(a, b, limit)
    if why:
        return {"state": "REFUSED", "why": why}
    truth = a["producesTruth"] if TRUTH_RANK[a["producesTruth"]] <= TRUTH_RANK[b["producesTruth"]] else b["producesTruth"]   # the weakest link
    provenance = dict(a.get("truthProvenance") or {a["name"]: a["producesTruth"]})
    provenance[b["name"]] = b["producesTruth"]
    return {"state": "COMPOSED", "name": name or "%s>%s" % (a["name"], b["name"]), "inputs": a["inputs"], "outputs": b["outputs"], "action": b["action"],
            "ceiling": max((a.get("ceiling", a["action"]), b["action"]), key=lambda x: ACTION_RANK[x]),          # exactly what the links need, never more
            "acceptsData": a["acceptsData"], "producesData": max((a["producesData"], b["producesData"]), key=lambda d: DATA_RANK[d]),
            "requiresTruth": a["requiresTruth"], "producesTruth": truth, "truthProvenance": provenance,           # every link keeps its own status (§094)
            "versions": sorted(set(a["versions"]) & set(b["versions"])), "failureStates": sorted(set(a["failureStates"]) | set(b["failureStates"])), "stage": "X1"}


def chain(*caps, name=None, limit=None):
    cur = caps[0]
    for nxt in caps[1:]:
        cur = compose(cur, nxt, limit=limit)
        if cur["state"] == "REFUSED":
            return cur
    if name:
        cur["name"] = name
    return cur


def propose(registry, existing=()):
    """The invention engine: every pairwise composition that passes, not already known. Proposals are LAB IDEAS (X0)."""
    out = []
    caps = list(registry.values())
    for a in caps:
        for b in caps:
            if a is b:
                continue
            c = compose(a, b)
            if c["state"] == "COMPOSED" and c["name"] not in existing:
                out.append({"proposal": c["name"], "stage": "X0", "whyNew": "no registered capability produces %s from %s" % (sorted(c["outputs"]), sorted(c["inputs"])),
                            "participants": [a["name"], b["name"]], "cheapestPrototype": "chain(%s, %s)" % (a["name"], b["name"]),
                            "authorityRisk": "ceiling %s" % c["ceiling"], "privacyRisk": "handles %s data" % c["producesData"], "likelyValue": "UNKNOWN until built and measured", "registered": False})
    return out
