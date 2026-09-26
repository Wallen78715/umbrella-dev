"""GENERIC ONBOARDING HARNESS (Track 2 §065-§068, §082): a new sovereign system plugs in without kernel changes.

DECLARE -> CONFORMANCE (the declaration is checked against the ACTUAL system: identity, exactly the declared
capabilities, valid responses, only declared truth states) -> REGISTER (only if conformant; registration grants NO
authority -- grants stay explicit) -> USE -> DISCONNECT (routes become PEER_NOT_CONNECTED; missions needing it are
refused at validation) -> RECONNECT (conformance again). An upgrade never silently replaces a peer: replace() is an
explicit, recorded transition, and a new capability is unusable until someone grants it (§067).
"""
import time

from . import authority as A, envelope as E, kernel as K

DECLARATION = ("systemId", "artifact", "adapter", "role", "capabilities", "schema", "truthSemantics", "authorityCeiling",
               "provenance", "privacy", "degradedBehaviour", "recovery", "tests")
NON_EXECUTING = ("ADVISORY", "VERIFY", "PRESENT", "MUTATE_SELF")
PROBE = "UMBRELLA_ONBOARDING"


class OnboardingRefused(ValueError):
    pass


def validate_declaration(d):
    errs = ["MISSING: %s" % k for k in DECLARATION if k not in d]
    if errs:
        return errs
    if d["authorityCeiling"] not in NON_EXECUTING:
        errs.append("CEILING_NOT_ALLOWED: %s (onboarding never grants execution)" % d["authorityCeiling"])
    if d["truthSemantics"] != "PRESERVE":
        errs.append("TRUTH_SEMANTICS_MUST_BE_PRESERVE")
    if d["privacy"] not in E.SENSITIVITY:
        errs.append("BAD_PRIVACY: %s" % d["privacy"])
    if not d["capabilities"]:
        errs.append("NO_CAPABILITIES")
    for c in d["capabilities"]:
        bad = [s for s in c.get("states", []) if s not in E.STATES]
        if not c.get("name") or not c.get("version") or not c.get("states") or bad:
            errs.append("BAD_CAPABILITY: %r" % c)
    return errs


def conformance(peer, d, now=None):
    """Probe the real peer through a scratch kernel. Findings name every disagreement with the declaration."""
    findings = validate_declaration(d)
    if findings:
        return {"conformant": False, "findings": findings}
    idt = peer.identity
    for k in ("systemId", "artifact", "adapter", "role"):
        if idt.get(k) != d[k]:
            findings.append("IDENTITY_MISMATCH: %s declared %r, observed %r" % (k, d[k], idt.get(k)))
    if idt.get("maxSensitivity", "INTERNAL") != d["privacy"]:                  # §042: declared privacy is the routing ceiling
        findings.append("IDENTITY_MISMATCH: privacy declared %r, the system handles %r" % (d["privacy"], idt.get("maxSensitivity", "INTERNAL")))
    declared = {c["name"]: c for c in d["capabilities"]}
    offered = set(peer.capabilities)                                     # every offered capability must be declared
    findings += ["EXTRA_CAPABILITY: %s offered but not declared" % c for c in sorted(offered - set(declared))]
    findings += ["MISSING_CAPABILITY: %s declared but not offered" % c for c in sorted(set(declared) - offered)]
    scratch = K.Kernel(A.Authority([{"principal": PROBE, "action": "ask", "target": d["systemId"], "capability": c,
                                     "purpose": "onboarding.conformance"} for c in sorted(set(declared) & offered)]))
    scratch.peers[d["systemId"]] = peer                                   # a private probe, not a registration
    t = time.time() if now is None else now
    for i, name in enumerate(sorted(set(declared) & offered)):
        env = {"requestId": "ONB-%s-%d" % (d["systemId"], i), "traceId": "onboarding", "correlationId": "onboarding",
               "parentRequest": None, "sourceSystem": PROBE, "targetSystem": d["systemId"], "sourceInstance": "harness",
               "targetCapability": name, "principal": "FOUNDER", "purpose": "onboarding.conformance",
               "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": declared[name]["version"],
               "createdAt": t, "expiresAt": t + 60, "freshnessCeiling": 30.0, "nonce": "ONB-N-%d" % i, "replayToken": "onb",
               "authorityCeiling": "ADVISORY", "truthSemantics": "PRESERVE", "provenance": ["onboarding probe"],
               "sensitivity": "INTERNAL", "expectedResponse": "any", "timeoutMs": 2000, "cancellation": "NOT_CANCELLABLE",
               "idempotencyKey": None, "payload": {}}
        r = scratch.route(env, now=t)
        if r["responder"] == K.KERNEL:
            findings.append("RESPONSE_INVALID: %s -> %s" % (name, r["refusalReason"]))
        elif r["state"] not in declared[name]["states"]:
            findings.append("UNDECLARED_STATE: %s answered %s, declared %s" % (name, r["state"], declared[name]["states"]))
    return {"conformant": not findings, "findings": findings, "probedAt": t}


def onboard(kernel, peer, d, report):
    if not report.get("conformant"):
        raise OnboardingRefused("NOT_CONFORMANT: %s" % report.get("findings"))
    kernel.register(peer)                                                 # identity collisions still refused (§048)
    kernel.trace.append({"requestId": None, "traceId": "onboarding", "parent": None, "from": "ONBOARDING",
                         "to": d["systemId"], "capability": None, "state": "ONBOARDED", "reason": d["artifact"]})


def replace(kernel, old_id, new_peer, d, report):
    """§066: an explicit, recorded version transition; never a silent overwrite; grants are untouched (§067)."""
    if not report.get("conformant"):
        raise OnboardingRefused("NOT_CONFORMANT: %s" % report.get("findings"))
    old = kernel.peers.get(old_id)
    if old is None or new_peer.identity["systemId"] != old_id:
        raise OnboardingRefused("REPLACE_TARGET_MISMATCH")
    kernel.unregister(old_id)
    kernel.register(new_peer)
    kernel.trace.append({"requestId": None, "traceId": "onboarding", "parent": None, "from": "ONBOARDING", "to": old_id,
                         "capability": None, "state": "REPLACED",
                         "reason": "%s -> %s" % (old.identity["artifact"], new_peer.identity["artifact"])})


def disconnect(kernel, system_id):
    kernel.unregister(system_id)
    kernel.trace.append({"requestId": None, "traceId": "onboarding", "parent": None, "from": "ONBOARDING", "to": system_id,
                         "capability": None, "state": "DISCONNECTED", "reason": "explicit disconnect"})
