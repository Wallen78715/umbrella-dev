"""UMBRELLA EDGE GATE -- one process per sovereign node. Powered by WHITEBOXX backbone 469293d.

The frozen backbone is imported unmodified and does the authority work it was built for: BackboneRequest scope
narrowing on every crossing, and for WRITE operations an AuthorityEnvelope bound to one action, one target, one use
and the payload digest, executed through the frozen execute(). The Edge adds, UMBRELLA-side: signed policy from the
Trust Core (whose public key is pinned at start), Core-signed route capabilities, its own Ed25519 key for signing
outbound transactions (never leaves this process), replay and usage accounting persisted to disk, Founder
confirmation for writes, and minimum-disclosure release of responses.

This is NOT a WHITEBOXX EDGE. No such component exists in frozen WHITEBOXX.
"""
import json
import os
import secrets
import sys
import time

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402
from umbrella import founder as F  # noqa: E402
from umbrella.canonical import canonical, digest  # noqa: E402
from umbrella.mesh import MESH_PROTOCOL_VERSION, POLICY_SCHEMA, POWERED_BY  # noqa: E402

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

WBX = os.environ["UMBRELLA_WBX_ROOT"]
sys.path.insert(0, WBX)
from backbone.loop import BackboneRequest, AuthorityEnvelope, execute, BoundaryViolation, AuthorityRefused  # noqa: E402

EDGE_ID, NODE_ID = os.environ["EDGE_ID"], os.environ["EDGE_NODE"]
STATE = os.environ["EDGE_STATE"]
CORE_KEY = os.environ["CORE_PUBLIC_KEY"]            # pinned: policy or capability signed by anything else is refused
FOUNDER_KEY = os.environ["FOUNDER_PUBLIC_KEY"]
CHALLENGE_TTL = float(os.environ.get("EDGE_CHALLENGE_TTL", "120"))
os.makedirs(STATE, exist_ok=True)

_SK = Ed25519PrivateKey.generate()                   # this Edge's identity; never serialised out of this process
EDGE_KEY = _SK.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
POLICY = None
PENDING = {}
CORE_STATE = {"state": "CORE_ONLINE", "since": None}


def _load(name):
    p = os.path.join(STATE, name)
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [json.loads(ln) for ln in f if ln.strip()]


def _append(name, obj):
    with open(os.path.join(STATE, name), "a") as f:
        f.write(json.dumps(obj) + "\n")
        f.flush()
        os.fsync(f.fileno())


SEEN = {r["txid"] for r in _load("seen-transactions.jsonl")}
USES = {}
for r in _load("capability-uses.jsonl"):
    USES[r["capId"]] = USES.get(r["capId"], 0) + 1
NONCES = {r["nonce"] for r in _load("founder-nonces.jsonl")}


def _unsigned(obj, field):
    return {k: v for k, v in obj.items() if k != field}


def refused(*why):
    return {"decision": "REFUSED", "edgeId": EDGE_ID, "reasons": list(why), "poweredBy": POWERED_BY}


# ------------------------------------------------------------------------------------------------ policy
def install_policy(bundle):
    global POLICY
    why = []
    if bundle.get("schema") != POLICY_SCHEMA:
        why.append("POLICY_SCHEMA_UNSUPPORTED: %r" % bundle.get("schema"))
    elif bundle.get("corePublicKey") != CORE_KEY or \
            not F.verify_signature(CORE_KEY, _unsigned(bundle, "coreSignature"), bundle.get("coreSignature", "")):
        why.append("POLICY_SIGNATURE_INVALID: not signed by the pinned Trust Core")
    elif bundle.get("edgeId") != EDGE_ID or bundle.get("nodeId") != NODE_ID:
        why.append("POLICY_FOR_ANOTHER_EDGE")
    elif POLICY is not None and bundle["policyVersion"] < POLICY["policyVersion"]:
        why.append("POLICY_DOWNGRADE: %s < installed %s" % (bundle["policyVersion"], POLICY["policyVersion"]))
    elif time.time() > bundle["expiresAt"]:
        why.append("POLICY_EXPIRED")
    if why:
        return refused(*why)
    POLICY = bundle
    if CORE_STATE["state"] == "CORE_UNAVAILABLE" and bundle["issuedAt"] > CORE_STATE["since"]:
        CORE_STATE.update(state="CORE_ONLINE", since=None)     # reconciled: a Core-signed policy issued AFTER the outage
    return {"decision": "POLICY_INSTALLED", "policyVersion": bundle["policyVersion"], "edgeId": EDGE_ID,
            "coreState": CORE_STATE["state"]}


def core_unavailable(since):
    """TIGHTEN-ONLY. Anyone may tell this Edge the Core is gone; nothing but a Core-signed policy issued after the
    outage began can bring it back (install_policy)."""
    if CORE_STATE["state"] == "CORE_ONLINE":
        CORE_STATE.update(state="CORE_UNAVAILABLE", since=float(since))
    return status()


def _policy_checks(txn):
    """(reasons, degraded). With the Core unreachable or the policy expired, this Edge knows only what its cached,
    Core-signed policy said: LAST_KNOWN_POLICY_PERMITTED, never CURRENTLY_AUTHORIZED."""
    if POLICY is None:
        return ["POLICY_MISSING: fail closed"], None
    why, now = [], time.time()
    expired = now > POLICY["expiresAt"]
    core_down = CORE_STATE["state"] == "CORE_UNAVAILABLE" or expired
    if txn.get("policyVersion", 0) > POLICY["policyVersion"]:
        why.append("POLICY_STALE_AT_EDGE: this Edge holds v%s, the transaction was authorized at v%s; fail closed"
                   % (POLICY["policyVersion"], txn.get("policyVersion")))
    elif txn.get("policyVersion", 0) < POLICY["policyVersion"]:
        why.append("POLICY_STALE_AT_SOURCE: transaction at v%s, current v%s"
                   % (txn.get("policyVersion"), POLICY["policyVersion"]))
    for end in (txn.get("sourceNode"), txn.get("destinationNode")):
        st = POLICY["nodes"].get(end, {}).get("state")
        if st != "CONNECTED":
            why.append("NODE_%s: %s" % (st or "UNKNOWN", end))
    routes = [r for r in POLICY["routes"] if r["source"] == txn.get("sourceNode")
              and r["destination"] == txn.get("destinationNode")]
    active = [r for r in routes if r["state"] == "ACTIVE" and txn.get("operation") in r["operations"]]
    if not routes:
        why.append("ROUTE_NOT_FOUND")
    elif not any(r["state"] == "ACTIVE" for r in routes):
        why.append("ROUTE_REVOKED")
    elif not active:
        why.append("OPERATION_NOT_ON_ROUTE: %s" % txn.get("operation"))
    elif active[0]["operations"][txn["operation"]]["classification"] != txn.get("classification"):
        why.append("CLASSIFICATION_MISMATCH")
    degraded = None
    if core_down and not why:
        spec = active[0]["operations"][txn["operation"]]
        reason = "CORE_UNAVAILABLE" if CORE_STATE["state"] == "CORE_UNAVAILABLE" else "POLICY_EXPIRED"
        since = min(x for x in (CORE_STATE["since"], POLICY["expiresAt"] if expired else None) if x is not None)
        grace = spec.get("degraded_read_seconds", 0)
        if spec["kind"] == "WRITE":
            why.append("WRITE_BLOCKED_NO_CORE: writes and protected actions fail closed without a current Trust Core")
        elif not grace:
            why.append("DEGRADED_READ_NOT_PERMITTED: %s and this route did not opt in to degraded reads" % reason)
        elif now > since + grace:
            why.append("DEGRADED_WINDOW_EXPIRED: the degraded allowance ended %.1f s ago" % (now - since - grace))
        else:
            degraded = {"mode": "DEGRADED_READ", "why": reason, "basis": "LAST_KNOWN_POLICY_PERMITTED",
                        "cachedPolicyVersion": POLICY["policyVersion"], "lastConfirmed": POLICY["issuedAt"],
                        "degradedSince": since, "allowanceExpiresAt": since + grace, "operation": txn["operation"],
                        "ceiling": "revocations issued after the cached policy cannot be seen by this Edge"}
    return why, degraded


def _capability_checks(txn):
    cap = txn.get("capability") or {}
    if not F.verify_signature(CORE_KEY, _unsigned(cap, "coreSignature"), cap.get("coreSignature", "")):
        return ["CAPABILITY_SIGNATURE_INVALID: not issued by the pinned Trust Core"]
    why = []
    for field, want in (("source", txn.get("sourceNode")), ("destination", txn.get("destinationNode")),
                        ("principal", txn.get("principal")), ("workspace", txn.get("workspace"))):
        if cap.get(field) != want:
            why.append("CAPABILITY_MISMATCH: %s" % field)
    if txn.get("operation") not in cap.get("operations", []):
        why.append("CAPABILITY_MISMATCH: operation")
    if time.time() > cap.get("expiresAt", 0):
        why.append("CAPABILITY_EXPIRED")
    if USES.get(cap.get("capId"), 0) >= cap.get("maxUses", 0):
        why.append("CAPABILITY_EXHAUSTED: %s of %s uses" % (USES.get(cap.get("capId"), 0), cap.get("maxUses")))
    return why


def _route_op(txn):
    for r in POLICY["routes"]:
        if r["source"] == txn["sourceNode"] and r["destination"] == txn["destinationNode"] and r["state"] == "ACTIVE" \
                and txn["operation"] in r["operations"]:
            return r["operations"][txn["operation"]]
    return None


# ------------------------------------------------------------------------------------------------ source side
def outbound(txn):
    why = []
    if txn.get("meshProtocol") != MESH_PROTOCOL_VERSION:
        why.append("MESH_PROTOCOL_UNSUPPORTED")
    if txn.get("sourceNode") != NODE_ID:
        why.append("SOURCE_IDENTITY_MISMATCH: this Edge guards %s, the transaction claims %s"
                   % (NODE_ID, txn.get("sourceNode")))
    if txn.get("payloadDigest") != digest(txn.get("payload")):
        why.append("PAYLOAD_DIGEST_MISMATCH")
    pw, degraded = _policy_checks(txn)
    why += pw + _capability_checks(txn)
    if why:
        return refused(*why)
    signed = dict(txn, sourceEdge=EDGE_ID)
    signed["sourceEdgeSignature"] = _SK.sign(canonical(_unsigned(signed, "payload"))).hex()
    return {"decision": "SOURCE_EDGE_AUTHORIZED", "transaction": signed, "edgeId": EDGE_ID, "degraded": degraded}


# ------------------------------------------------------------------------------------------------ destination side
def _inbound_checks(txn):
    why = []
    if txn.get("meshProtocol") != MESH_PROTOCOL_VERSION:
        why.append("MESH_PROTOCOL_UNSUPPORTED")
    if txn.get("destinationNode") != NODE_ID:
        why.append("DESTINATION_MISMATCH: this Edge guards %s" % NODE_ID)
    if txn.get("payloadDigest") != digest(txn.get("payload")):
        why.append("PAYLOAD_DIGEST_MISMATCH")
    src = (POLICY or {}).get("nodes", {}).get(txn.get("sourceNode"), {})
    if txn.get("sourceEdge") != src.get("edgeId") or not src.get("edgeKey") or not F.verify_signature(
            src["edgeKey"], _unsigned(_unsigned(txn, "payload"), "sourceEdgeSignature"),
            txn.get("sourceEdgeSignature", "")):
        why.append("SOURCE_EDGE_SIGNATURE_INVALID: not signed by the source node's bound Edge")
    if txn.get("transactionId") in SEEN:
        why.append("REPLAY: transaction %s was already accepted here" % txn.get("transactionId"))
    pw, degraded = _policy_checks(txn)
    return why + pw + _capability_checks(txn), degraded


def _account(txn):
    SEEN.add(txn["transactionId"])
    _append("seen-transactions.jsonl", {"txid": txn["transactionId"]})
    cid = txn["capability"]["capId"]
    USES[cid] = USES.get(cid, 0) + 1
    _append("capability-uses.jsonl", {"capId": cid})


def _release(txn, response):
    """Minimum disclosure: release exactly the route's declared fields; refuse a response missing any."""
    spec = _route_op(txn)
    fields = spec["response_fields"]
    if not isinstance(response, dict) or any(f not in response for f in fields):
        return None, None, ["MALFORMED_RESPONSE: the destination did not return the declared fields %s" % fields]
    released = {f: response[f] for f in fields}
    return released, sorted(set(response) - set(fields)), []


def _deliver(txn):
    back = H.callback("deliver", {"transactionId": txn["transactionId"], "node": NODE_ID,
                                  "operation": txn["operation"], "target": txn["target"], "payload": txn["payload"]})
    return back["response"]


def _request(txn, path):
    cap = txn["capability"]
    req = BackboneRequest(txn["transactionId"], txn["principal"], txn["principal"], cap["capId"], txn["workspace"],
                          txn["operation"], set(cap["operations"]), path=path)
    req.narrow({txn["operation"]})                   # frozen backbone: scope may stay equal or narrow, never widen
    return req


def _done(txn, response, backbone, degraded=None):
    released, withheld, why = _release(txn, response)
    if why:
        return refused(*why)
    return {"decision": "DELIVERED", "edgeId": EDGE_ID, "response": released, "responseDigest": digest(released),
            "withheldFields": withheld, "backbone": backbone, "poweredBy": POWERED_BY, "degraded": degraded}


def inbound(txn):
    why, degraded = _inbound_checks(txn)
    if why:
        return refused(*why)
    spec = _route_op(txn)
    try:
        req = _request(txn, "WRITE" if spec["kind"] == "WRITE" else "READ")
    except BoundaryViolation as e:
        return refused("SCOPE: %s" % e)
    _account(txn)
    if spec["kind"] == "WRITE":
        now = time.time()
        c = {"kind": "EDGE_WRITE", "challengeId": secrets.token_hex(16), "nonce": secrets.token_hex(16),
             "transactionId": txn["transactionId"], "edgeId": EDGE_ID, "principal": txn["principal"],
             "workspace": txn["workspace"], "operation": txn["operation"], "target": txn["target"],
             "payloadDigest": txn["payloadDigest"], "issuedAt": now, "expiresAt": now + CHALLENGE_TTL}
        PENDING[c["challengeId"]] = (c, txn)
        return {"decision": "FOUNDER_CONFIRMATION_REQUIRED", "challenge": c, "edgeId": EDGE_ID}
    try:
        response = _deliver(txn)
    except Exception as e:
        return refused("DESTINATION_FAILED: %s" % e)
    return _done(txn, response, {"path": req["path"], "scope": sorted(req["observation_scope"])}, degraded)


def confirm(challengeId, signer, signature, payload):
    item = PENDING.get(challengeId)
    if item is None:
        return refused("no such challenge was issued by this Edge")
    c, txn = item
    if c["nonce"] in NONCES:
        return refused("REPLAY: this Founder confirmation was already used")
    if signer != F.key_id(FOUNDER_KEY) or not F.verify_signature(FOUNDER_KEY, c, signature):
        return refused("FOUNDER_SIGNATURE_INVALID: does not verify over the challenge this Edge issued")
    NONCES.add(c["nonce"])
    _append("founder-nonces.jsonl", {"nonce": c["nonce"]})
    if time.time() > c["expiresAt"]:
        return refused("EXPIRED: the Founder confirmation arrived after the challenge expired")
    why, _ = _policy_checks(txn)                     # policy -- or the Core -- may have changed while the Founder decided
    if why:
        return refused(*why)
    req = _request(txn, "WRITE")
    req._d["decision"] = "authorize"                 # the Founder's, established by the verified signature above
    env = AuthorityEnvelope(txn["principal"], txn["capability"]["capId"], txn["workspace"], txn["operation"],
                            txn["target"], set(txn["capability"]["operations"]),
                            manifest={"payloadDigest": c["payloadDigest"]},
                            ttl_seconds=max(0.0, c["expiresAt"] - time.time()))
    env.confirm_by_human()                           # only after a verified Founder-channel signature
    box = {}

    def executor():
        box["response"] = _deliver(dict(txn, payload=payload))
        return {"state": "SUCCEEDED"}
    try:
        result = execute(req, env, txn["operation"], txn["target"], executor,
                         manifest={"payloadDigest": digest(payload)})
    except (BoundaryViolation, AuthorityRefused) as e:
        return refused(str(e))
    if result["state"] != "SUCCEEDED":
        return refused("WHITEBOXX_BACKBONE_%s: %s" % (result["state"], "; ".join(result.get("why_not", [])) or
                                                     result.get("detail", {}).get("error", "")))
    out = _done(txn, box["response"], {"path": "WRITE", "backboneState": result["state"], "envelopeId": env.id})
    out["confirmationStatus"] = F.CONFIRMATION_STATUS
    return out


def status():
    now = time.time()
    policy_state = ("POLICY_MISSING" if POLICY is None else "POLICY_EXPIRED" if now > POLICY["expiresAt"]
                    else "POLICY_CACHED_ONLY" if CORE_STATE["state"] == "CORE_UNAVAILABLE" else "POLICY_CURRENT")
    return {"edgeId": EDGE_ID, "pid": os.getpid(), "policyVersion": POLICY["policyVersion"] if POLICY else 0,
            "policyExpiresAt": POLICY["expiresAt"] if POLICY else None, "policyState": policy_state,
            "coreState": CORE_STATE["state"], "coreUnavailableSince": CORE_STATE["since"],
            "nodeState": (POLICY or {}).get("nodes", {}).get(NODE_ID, {}).get("state")}


def hello():
    return {"edgeId": EDGE_ID, "nodeId": NODE_ID, "edgeKey": EDGE_KEY, "poweredBy": POWERED_BY,
            "backbone": H.git_identity(WBX)}


H.serve({"hello": hello, "status": status, "install_policy": install_policy, "core_unavailable": core_unavailable, "outbound": outbound, "inbound": inbound,
         "confirm": confirm})
