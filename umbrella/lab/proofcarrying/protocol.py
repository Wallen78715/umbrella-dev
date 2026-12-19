"""PROOF-CARRYING REQUESTS AND RESPONSES. A request carries what authorizes it under the policy in force: identity proof
(a real Ed25519 signature over the canonical request), an authority proof (a grant id the receiver's calculus can
resolve), purpose, policy version, capability version, provenance, freshness, evidence dependencies (content refs) and,
for consequential actions, a human approval reference. A response carries responder identity, computation identity,
a TRUTH STATUS from the claim ontology, evidence scope, freshness, provenance, assumptions, uncertainty, policy context
and execution state. A receiver rejects incomplete proof context instead of guessing; an illegal ontology conversion
(INFERENCE presented as VERIFICATION) and a dropped SIMULATION mark are detected downstream."""
import hashlib
import json
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ...canonical import canonical
from ..vocabulary import normalize

REQ_PROOF = ("requestId", "sender", "capability", "capabilityVersion", "purpose", "policyVersion", "authorityProof", "provenance", "issuedAt", "expiresAt", "evidenceDependencies", "action")
RESP_PROOF = ("requestId", "responder", "computationId", "truthStatus", "evidenceScope", "freshness", "provenance", "assumptions", "uncertainty", "policyContext", "executionState")
ONTOLOGY = ("OBSERVATION", "ASSERTION", "DERIVATION", "INFERENCE", "HYPOTHESIS", "VERIFICATION", "DECISION", "EXECUTION_RESULT", "SIMULATION", "COUNTERFACTUAL")
CONSEQUENTIAL = ("mutate", "execute", "act", "write")
# legal conversions downstream: a claim may only be presented as itself or something WEAKER; nothing becomes VERIFICATION/OBSERVATION/DECISION
WEAKER = {"OBSERVATION": {"ASSERTION", "DERIVATION"}, "VERIFICATION": {"ASSERTION"}, "EXECUTION_RESULT": {"ASSERTION"}, "DECISION": set(),
          "DERIVATION": {"ASSERTION", "INFERENCE"}, "INFERENCE": {"HYPOTHESIS"}, "ASSERTION": set(), "HYPOTHESIS": set(), "SIMULATION": set(), "COUNTERFACTUAL": set()}
MAX_LIFETIME = 300.0
SKEW = 30.0
MAX_REQUEST_BYTES = 64 * 1024
TYPES = {"requestId": str, "sender": str, "capability": str, "capabilityVersion": str, "purpose": str, "policyVersion": str, "authorityProof": str, "provenance": dict,
         "issuedAt": (int, float), "expiresAt": (int, float), "evidenceDependencies": list, "action": str}


def sign_request(req, private_key):
    return {"request": req, "signature": private_key.sign(canonical(req)).hex()}


def accept_request(wrapper, trust, authority, policy_version, capability_versions, evidence_store, decisions, now=None):
    """Every reason to refuse; an empty list means the request proves itself under the policy in force."""
    now = time.time() if now is None else now
    if not isinstance(wrapper, dict) or set(wrapper) != {"request", "signature"} or not isinstance(wrapper["request"], dict):
        return ["INCOMPLETE_PROOF_CONTEXT: unsigned or malformed wrapper"]
    r = wrapper["request"]
    missing = [k for k in REQ_PROOF if k not in r]
    if missing:
        return ["INCOMPLETE_PROOF_CONTEXT: missing %s" % ", ".join(missing)]
    bad = [k for k, t in TYPES.items() if not isinstance(r[k], t) or isinstance(r[k], bool)] + [k for k in ("evidenceDependencies",) if not all(isinstance(x, str) for x in r[k])]
    if bad:
        return ["MALFORMED_FIELD: %s" % ", ".join(sorted(set(bad)))]     # found by the attack generator: wrong types were accepted or crashed the receiver
    if len(canonical(r)) > MAX_REQUEST_BYTES:
        return ["REQUEST_TOO_LARGE: at most %d bytes" % MAX_REQUEST_BYTES]
    why = []
    key = trust.get(r["sender"])
    if key is None:
        why.append("UNKNOWN_SENDER")
    else:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(bytes.fromhex(wrapper["signature"]), canonical(r))
        except (InvalidSignature, ValueError, TypeError):
            why.append("IDENTITY_PROOF_FAILED")
    if r["policyVersion"] != policy_version:
        why.append("POLICY_VERSION_MISMATCH: request under %s, policy in force %s" % (r["policyVersion"], policy_version))
    if capability_versions.get(r["capability"]) != r["capabilityVersion"]:
        why.append("CAPABILITY_VERSION_MISMATCH")
    if not (isinstance(r["issuedAt"], (int, float)) and isinstance(r["expiresAt"], (int, float))) or r["expiresAt"] <= r["issuedAt"] or r["expiresAt"] - r["issuedAt"] > MAX_LIFETIME:
        why.append("FRESHNESS_WINDOW_INVALID")
    elif now >= r["expiresAt"]:
        why.append("EVIDENCE_STALE: request expired")
    elif r["issuedAt"] > now + SKEW:
        why.append("FUTURE_REQUEST: issued %.0fs ahead of the receiver's clock" % (r["issuedAt"] - now))   # found by the attack generator
    for ref in r["evidenceDependencies"]:
        if ref not in evidence_store:
            why.append("EVIDENCE_DEPENDENCY_UNRESOLVED: %s" % ref)
        else:
            e = evidence_store[ref] if isinstance(evidence_store, dict) else None
            if isinstance(e, dict) and e.get("validUntil") is not None and now >= e["validUntil"]:
                why.append("EVIDENCE_DEPENDENCY_STALE: %s valid until %s, judged at %s by the receiver's clock" % (ref, e["validUntil"], now))   # Pass 8
    if normalize(r["action"]) in CONSEQUENTIAL:
        d = decisions.get(r.get("humanApproval") or "")
        if not d or d.get("status") != "CURRENT":
            why.append("HUMAN_APPROVAL_REQUIRED: no CURRENT decision referenced for a consequential action")
        else:                                                                # Pass 8: an approval approves ONE thing, named in it
            ap = d.get("approves")
            asked = {"action": normalize(r["action"]), "capability": r["capability"], "purpose": r["purpose"]}
            if "parametersDigest" in r:
                asked["parametersDigest"] = r["parametersDigest"]
            if not isinstance(ap, dict) or not ap:
                why.append("HUMAN_APPROVAL_UNSCOPED: decision %s does not say what it approves" % r.get("humanApproval"))
            elif any(normalize(str(ap.get(k))) != normalize(str(v)) if k == "action" else ap.get(k) != v for k, v in asked.items() if k in ap or k != "parametersDigest"):
                why.append("HUMAN_APPROVAL_FOR_ANOTHER_ACTION: decision %s approves %s, the request asks %s" % (r.get("humanApproval"), ap, asked))
    v = authority.permits(r["sender"], r["action"], r["capability"], r["purpose"], now, decisions=({k: d.get("status") for k, d in decisions.items()}))
    if not v["permitted"]:
        why.append("AUTHORITY_DENIED: " + "; ".join(v["why"]))
    elif v["grant"] != r["authorityProof"]:
        why.append("AUTHORITY_PROOF_MISMATCH: the request names %s, the policy grants under %s" % (r["authorityProof"], v["grant"]))
    return why


def make_response(req, responder, truth_status, result, evidence_scope, provenance, uncertainty, policy_version, execution_state, assumptions=(), fresh_until=None, now=None):
    assert truth_status in ONTOLOGY
    now = time.time() if now is None else now
    comp = "C-" + hashlib.sha256(json.dumps([responder, req["requestId"], result, truth_status], sort_keys=True, default=str).encode()).hexdigest()[:12]
    return {"requestId": req["requestId"], "responder": responder, "computationId": comp, "truthStatus": truth_status, "result": result, "evidenceScope": list(evidence_scope),
            "freshness": {"observedAt": now, "validUntil": fresh_until}, "provenance": provenance, "assumptions": list(assumptions), "uncertainty": uncertainty,
            "policyContext": policy_version, "executionState": execution_state}


def accept_response(resp, req):
    """Downstream: reject incomplete proof context; a response must answer THIS request; the truth status must be legal."""
    if not isinstance(resp, dict):
        return ["INCOMPLETE_PROOF_CONTEXT: not an object"]
    missing = [k for k in RESP_PROOF if k not in resp]
    if missing:
        return ["INCOMPLETE_PROOF_CONTEXT: missing %s" % ", ".join(missing)]
    why = []
    if resp["requestId"] != req["requestId"]:
        why.append("CORRELATION_MISMATCH")
    if resp["truthStatus"] not in ONTOLOGY:
        why.append("UNKNOWN_TRUTH_STATUS")
    if resp["uncertainty"] in (None, ""):
        why.append("UNCERTAINTY_MISSING")
    return why


def present(resp, as_status):
    """Presenting a claim downstream may only weaken it. SIMULATION can never be presented as anything else."""
    have = resp["truthStatus"]
    if as_status == have:
        return {"ok": True, "truthStatus": have}
    if have == "SIMULATION" or as_status not in WEAKER.get(have, set()):
        return {"ok": False, "why": "ILLEGAL_CONVERSION: %s may not be presented as %s" % (have, as_status)}
    return {"ok": True, "truthStatus": as_status}
