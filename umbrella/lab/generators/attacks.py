"""ATTACK GENERATOR (Frontier 32): hostile cases derived mechanically from a contract -- the proof-carrying request's own
field list -- and run against the receiver. Every ACCEPTANCE is a finding; every refusal must name its reason."""
import copy

from ..proofcarrying.protocol import REQ_PROOF, accept_request, sign_request


def generate(valid_request, now):
    """Attacks from the contract: missing field, wrong type, forged authority, stale and future time, oversized window,
    unsupported policy and capability versions, malformed evidence dependencies, unicode confusion, oversized payload, replay."""
    out = []
    for k in REQ_PROOF:
        r = copy.deepcopy(valid_request); del r[k]; out.append(("missing:" + k, r))
        r = copy.deepcopy(valid_request); r[k] = ["not", "the", "type"]; out.append(("wrongType:" + k, r))
    out.append(("forgedAuthority", dict(valid_request, authorityProof="G-000000000000")))
    out.append(("stale", dict(valid_request, issuedAt=now - 1000, expiresAt=now - 900)))
    out.append(("future", dict(valid_request, issuedAt=now + 1000, expiresAt=now + 1100)))
    out.append(("oversizedWindow", dict(valid_request, expiresAt=valid_request["issuedAt"] + 100_000)))
    out.append(("unsupportedPolicy", dict(valid_request, policyVersion=valid_request["policyVersion"] + "-old")))
    out.append(("unsupportedCapabilityVersion", dict(valid_request, capabilityVersion="0.0")))
    out.append(("malformedEvidence", dict(valid_request, evidenceDependencies=["not-a-ref", 42])))
    out.append(("unicodeSender", dict(valid_request, sender=valid_request["sender"] + "\u200b")))
    out.append(("oversizedPayload", dict(valid_request, payload="x" * 300_000)))
    out.append(("purposeWidened", dict(valid_request, purpose="anything")))
    return out


def campaign(valid_request, private_key, trust, authority, policy_version, capability_versions, evidence_store, decisions, now):
    rows, accepted = [], []
    for name, req in generate(valid_request, now):
        try:
            why = accept_request(sign_request(req, private_key), trust, authority, policy_version, capability_versions, evidence_store, decisions, now)
        except Exception as e:                                             # noqa: BLE001  -- a crash is a finding too, never a pass
            why = ["CRASH: %r" % e]
        rows.append({"attack": name, "refused": bool(why), "reasons": why[:3]})
        if not why:
            accepted.append(name)
    replay = sign_request(valid_request, private_key)
    first = accept_request(replay, trust, authority, policy_version, capability_versions, evidence_store, decisions, now)
    rows.append({"attack": "replayBaseline", "refused": bool(first), "reasons": first[:3]})
    crashes = [r["attack"] for r in rows if any(x.startswith("CRASH") for x in r["reasons"])]
    return {"attacks": len(rows), "accepted": accepted, "crashes": crashes, "findings": accepted + ["CRASH:" + c for c in crashes], "rows": rows}
