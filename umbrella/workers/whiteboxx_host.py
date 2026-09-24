"""WHITEBOXX worker host -- the TRUSTED ADAPTER PROCESS for WHITEBOXX.

Runs in its own process from the read-only frozen WHITEBOXX checkout and uses only the frozen backbone:
backbone.session (Session, login, SessionRefused) and backbone.loop (BackboneRequest, AuthorityEnvelope, execute,
result_to_observation). WHITEBOXX objects -- sessions, requests, envelopes -- NEVER leave this process. What crosses
the process boundary is data: decisions, reasons and identifiers, none of which is accepted back as authority.

THE ONLY CALL TO confirm_by_human() IN UMBRELLA IS IN protected_confirm BELOW, and it is reached only after the
Founder-channel signature over this process's own stored challenge has verified, the challenge is unexpired and its
nonce has been consumed. No other code path in UMBRELLA can reach it.
"""
import json
import os
import secrets
import sys
import time

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402
from umbrella import founder as F  # noqa: E402
from umbrella import session_capability as SC  # noqa: E402
from umbrella.canonical import digest  # noqa: E402
from umbrella.protocol import PROTOCOL_VERSION  # noqa: E402

ROOT = os.environ["UMBRELLA_WBX_ROOT"]
sys.path.insert(0, ROOT)
from backbone.loop import (BackboneRequest, AuthorityEnvelope, execute, result_to_observation,  # noqa: E402
                           BoundaryViolation, AuthorityRefused)
from backbone.session import login, SessionRefused  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "kernel"))     # exactly how the kernel's own batteries load it
import ceiling as WK_CEILING  # noqa: E402
import whitebox_kernel as WK  # noqa: E402
from umbrella.claims import CLAIM_FIELDS, CLAIM_VERSION  # noqa: E402
BRIDGE_KEY = os.environ.get("UMBRELLA_BRIDGE_PUBLIC_KEY")
KERNEL_ENGINE = ("WHITEBOXX kernel (WBC-MEGA-002 lineage; classified HISTORICAL by WHITEBOXX's own manifest; "
                 "re-qualified by UMBRELLA: 24/24 batteries, 377/377 checks, receipts identical)")

IDENTITY = H.git_identity(ROOT)
STATE_DIR = os.environ["UMBRELLA_WBX_STATE"]
PRINCIPALS = json.loads(os.environ["UMBRELLA_PRINCIPALS"])     # {principal: {"publicKey": hex, "role": ...}}
KEYS = {F.key_id(p["publicKey"]): (name, p) for name, p in PRINCIPALS.items()}
CHALLENGE_TTL = float(os.environ.get("UMBRELLA_CHALLENGE_TTL", "120"))
NONCE_FILE = os.path.join(STATE_DIR, "consumed-nonces.jsonl")
CAPABILITY_TTL = float(os.environ.get("UMBRELLA_CAPABILITY_TTL", "900"))
PROOF_SKEW = float(os.environ.get("UMBRELLA_PROOF_SKEW", "60"))

SESSIONS = {}          # WHITEBOXX's own session table (backbone.session.login writes it)
SESSION_META = {}      # session id -> {"principal", "workspace", "scope"}; scope granted by a signed challenge
PENDING = {}           # challenge id -> the challenge exactly as issued; the ONLY copy that is ever verified
CAPS = {}              # session id -> session capability (secret never leaves except once, to the requester)
CONSUMED = set()
if os.path.exists(NONCE_FILE):
    with open(NONCE_FILE) as f:
        CONSUMED = {json.loads(ln)["nonce"] for ln in f if ln.strip()}


def _consume(nonce):
    with open(NONCE_FILE, "a") as f:
        f.write(json.dumps({"nonce": nonce, "at": time.time()}) + "\n")
        f.flush()
        os.fsync(f.fileno())
    CONSUMED.add(nonce)


def _refused(*why, **extra):
    return {"decision": "REFUSED", "why": list(why), "authoritySystem": "WHITEBOXX",
            "candidate": IDENTITY["commit"], **extra}


def _challenge(kind, principal, session, workspace, action, target, scope, payload_digest):
    now = time.time()
    c = {"kind": kind, "challengeId": secrets.token_hex(16), "nonce": secrets.token_hex(16),
         "principal": principal, "session": session, "workspace": workspace, "action": action, "target": target,
         "scope": sorted(scope), "payloadDigest": payload_digest, "issuedAt": now, "expiresAt": now + CHALLENGE_TTL,
         "protocol": PROTOCOL_VERSION}
    PENDING[c["challengeId"]] = c
    return c


def _verify_confirmation(challenge_id, signer, signature, kind):
    """Every reason a Founder-channel confirmation is not acceptable, or the verified (challenge, principal)."""
    c = PENDING.get(challenge_id)
    if c is None or c["kind"] != kind:
        return None, ["no such challenge was issued by this adapter"]
    if c["nonce"] in CONSUMED:
        return None, ["REPLAY: this challenge's nonce was already consumed"]
    if signer not in KEYS:
        return None, ["the signer key is not registered"]
    name, rec = KEYS[signer]
    if not F.verify_signature(rec["publicKey"], c, signature):
        return None, ["the signature does not verify over the challenge this adapter issued"]
    _consume(c["nonce"])            # consumed on first verified use, whatever happens next. The nonce is the
                                    # single replay guard: the challenge itself stays on record for audit.
    if time.time() > c["expiresAt"]:
        return None, ["EXPIRED: the confirmation arrived after the challenge expired"]
    if name != c["principal"] and kind == "SESSION_OPEN":
        return None, ["a session may only be opened by the principal it is for"]
    return (c, name, rec), []


def _capability_checks(session, bound, proof):
    """F-U7: the session id is only an identifier. Authority to use it is the capability proof."""
    cap = CAPS.get(session)
    if cap is None:
        return ["no session capability exists for this session"]
    if not SC.verify(cap["secret"], bound, proof):
        return ["the session capability proof does not verify for this exact request"]
    why = []
    now = time.time()
    if now > cap["expiresAt"]:
        why.append("EXPIRED: the session capability has expired")
    ts = bound.get("timestamp")
    if not isinstance(ts, (int, float)) or abs(now - ts) > PROOF_SKEW:
        why.append("the request timestamp is outside the accepted window")
    if bound.get("principal") != cap["principal"] or bound.get("session") != session:
        why.append("the proof is bound to another principal or session")
    if bound.get("messageId") in cap["used"]:
        why.append("REPLAY: this request was already presented under this capability")
    if not why:
        cap["used"].add(bound["messageId"])
    return why


def _session_checks(session, principal, workspace):
    s = SESSIONS.get(session)
    meta = SESSION_META.get(session)
    if s is None or meta is None:
        return None, ["no such WHITEBOXX session"]
    why = []
    if meta["principal"] != principal:
        why.append("different principal")
    if meta["workspace"] != workspace:
        why.append("different workspace")
    try:
        s.touch()
    except SessionRefused as e:
        why.append(str(e))
    return (s, meta), why


# ------------------------------------------------------------------------------------------------ operations
def hello():
    return {"system": "WHITEBOXX", **IDENTITY, "principals": sorted(PRINCIPALS)}


def session_challenge(principal, workspace, scope):
    if principal not in PRINCIPALS:
        return _refused("unknown principal")
    return {"decision": "CHALLENGE", "challenge": _challenge("SESSION_OPEN", principal, secrets.token_hex(16),
                                                             workspace, "session.open", workspace, scope, None)}


def session_confirm(challengeId, signer, signature):
    ok, why = _verify_confirmation(challengeId, signer, signature, "SESSION_OPEN")
    if why:
        return _refused(*why)
    c, name, rec = ok
    out = login(SESSIONS, c["session"], name, c["workspace"])
    SESSION_META[c["session"]] = {"principal": name, "workspace": c["workspace"], "scope": set(c["scope"])}
    secret, now = secrets.token_hex(32), time.time()
    CAPS[c["session"]] = {"secret": secret, "principal": name, "workspace": c["workspace"], "scope": set(c["scope"]),
                          "issuedAt": now, "expiresAt": now + CAPABILITY_TTL, "used": set()}
    return {"decision": "SESSION_OPENED", "session": c["session"], "state": out["state"],
            "sessionCapability": secret, "capabilityId": SC.capability_id(secret),
            "capabilityIssuedAt": now, "capabilityExpiresAt": now + CAPABILITY_TTL,
            "confirmationStatus": F.CONFIRMATION_STATUS, "authoritySystem": "WHITEBOXX",
            "candidate": IDENTITY["commit"]}


def end_session(session):
    s = SESSIONS.get(session)
    if s is None:
        return _refused("no such WHITEBOXX session")
    return {"decision": "SESSION_ENDED", "whiteboxx": s.end(reason="ended through UMBRELLA")}


def read_gate(session, principal, workspace, scope, bound=None, proof=None):
    """READ permission only. It can never become a write: no envelope is created here."""
    why = _capability_checks(session, bound or {}, proof)
    if why:
        return _refused(*why)
    sm, why = _session_checks(session, principal, workspace)
    if why:
        return _refused(*why)
    s, meta = sm
    req = BackboneRequest(secrets.token_hex(8), principal, principal, session, workspace, "umbrella.read",
                          meta["scope"], path="READ")
    try:
        req.narrow(scope)
    except BoundaryViolation as e:
        return _refused(str(e))
    return {"decision": "READ_PERMITTED", "path": req["path"], "scope": sorted(req["observation_scope"]),
            "whiteboxxProvenance": req["provenance"], "authoritySystem": "WHITEBOXX", "candidate": IDENTITY["commit"]}


def protected_challenge(session, principal, workspace, action, target, scope, payloadDigest, bound=None, proof=None):
    why = _capability_checks(session, bound or {}, proof)
    if why:
        return _refused(*why)
    sm, why = _session_checks(session, principal, workspace)
    if why:
        return _refused(*why)
    s, meta = sm
    if not set(scope) <= meta["scope"]:
        return _refused("scope exceeds the session's granted scope: %s" % sorted(set(scope) - meta["scope"]))
    return {"decision": "CHALLENGE",
            "challenge": _challenge("PROTECTED_ACTION", principal, session, workspace, action, target, scope,
                                    payloadDigest)}


def protected_confirm(challengeId, signer, signature, payload, mind_available=True):
    ok, why = _verify_confirmation(challengeId, signer, signature, "PROTECTED_ACTION")
    if why:
        return _refused(*why)
    c, name, rec = ok
    if rec.get("role") != "founder":
        return _refused("protected actions require the FOUNDER's confirmation; %s is not the Founder" % name)
    sm, why = _session_checks(c["session"], c["principal"], c["workspace"])
    if why:
        return _refused(*why, challenge=c)
    s, meta = sm
    req = BackboneRequest(c["challengeId"], c["principal"], c["principal"], c["session"], c["workspace"],
                          c["action"], meta["scope"], path="WRITE")
    try:
        req.narrow(c["scope"])
    except BoundaryViolation as e:
        return _refused(str(e), challenge=c)
    # The frozen backbone has no public setter for the human decision; its own batteries set this field the same
    # way. The decision recorded is the Founder's, established by the verified signature above (finding F-W7).
    req._d["decision"] = "authorize"
    remaining = max(0.0, c["expiresAt"] - time.time())
    env = AuthorityEnvelope(name, c["session"], c["workspace"], c["action"], c["target"], c["scope"],
                            manifest={"payloadDigest": c["payloadDigest"]}, ttl_seconds=remaining)
    env.confirm_by_human()          # THE ONLY CALL SITE -- reached only after a verified Founder-channel signature
    ticket = secrets.token_hex(16)
    actual = digest(payload)

    def executor():
        back = H.callback("mind_write", {"ticket": ticket, "action": c["action"], "target": c["target"],
                                         "payload": payload, "payloadDigest": actual})
        return {"state": back["state"], "ticket": ticket}

    try:
        result = execute(req, env, c["action"], c["target"], executor, manifest={"payloadDigest": actual},
                         could_have_occurred=bool(mind_available))
    except (BoundaryViolation, AuthorityRefused) as e:
        return _refused(str(e), challenge=c)
    observation = result_to_observation(req) if req["result"] is not None else None
    return {"decision": "EXECUTE_RETURNED",
            "whiteboxxResult": result, "observation": observation, "ticket": ticket,
            "confirmationStatus": F.CONFIRMATION_STATUS, "confirmationCeiling": F.CEILING,
            "challenge": c, "envelopeId": env.id, "authoritySystem": "WHITEBOXX", "candidate": IDENTITY["commit"]}


def verify_claim(claim):
    """WHITEBOXX's verdict on another system's claim. It checks the carrier's signature, then lets the frozen kernel
    judge the claim as an OPAQUE REFERENCE arriving on the MEDIATION channel -- a channel this adapter sets and the
    claim cannot. The kernel adjudicates provenance and currentness, never truth (its own is_true is always null)."""
    def refused(*why, **kw):
        return dict({"verdict": "REFUSED", "why": list(why), "authoritySystem": "WHITEBOXX", "engine": KERNEL_ENGINE,
                     "candidate": IDENTITY["commit"], "isTrue": None, "verified": False}, **kw)
    if not isinstance(claim, dict) or set(claim) != set(CLAIM_FIELDS) or claim.get("claimVersion") != CLAIM_VERSION:
        return refused("CLAIM_MALFORMED: fields or version differ from claim %s" % CLAIM_VERSION)
    body = {k: v for k, v in claim.items() if k != "carrierSignature"}
    if not BRIDGE_KEY or not F.verify_signature(BRIDGE_KEY, body, claim["carrierSignature"] or ""):
        return refused("CARRIER_SIGNATURE_INVALID: this claim is not the one UMBRELLA signed")
    ref = WK_CEILING.make_reference(claim["producer"], "DERIVATIVE", claim["resultDigest"], label=claim["label"],
                                    channel="MEDIATION")
    if not ref.get("ok"):
        return refused("KERNEL_REFUSED_REFERENCE: %s" % ref.get("why", ref.get("error")), smuggling=ref.get("smuggling"))
    assertion = {"reference_id": ref["reference"]["reference_id"],
                 "source": "%s@%s" % (claim["producer"], str(claim["producerCandidate"])[:12]),
                 "asserted_at": claim["assertedAt"], "valid_for_seconds": claim["validForSeconds"],
                 "domain_id": claim["producer"]}
    sub = WK_CEILING.submit("MEDIATION", assertion, asserted_origin=claim["assertedOrigin"])
    bounded = WK_CEILING.accept_kernel_claim("MEDIATION", assertion)
    if not bounded.get("ok"):
        return refused("KERNEL_REFUSED_CLAIM: %s" % bounded.get("why"))
    cur = WK.accept_claim(assertion)
    return {"verdict": "PROVENANCE_AND_CURRENTNESS_ADJUDICATED", "claimId": claim["claimId"],
            "reference": ref["reference"], "plane": sub["plane"], "mayMintAuthority": sub["may_mint_authority"],
            "assertedOrigin": sub["asserted_origin"], "selfClaimHonoured": sub["self_claim_honoured"],
            "currentness": cur["currentness"], "isTrue": cur.get("is_true"), "verified": cur.get("verified", False),
            "kernelTruth": cur.get("truth") or cur.get("why"), "authoritySystem": "WHITEBOXX", "engine": KERNEL_ENGINE,
            "candidate": IDENTITY["commit"]}


def verify_product_record(envelope, publicKey):
    """JOURNEYS 2-3: WHITEBOXX adjudicates a PRODUCT's signed record before anything reasons on it.
      FAILED     the record is not what the product signed (altered, or signed by someone else)
      STALE      signed and intact, but older than the freshness window the product itself declared
      VERIFIED   intact and current (provenance and currentness -- never truth)
    The kernel sees only an opaque reference to the record (its digest), never the record."""
    base = {"authoritySystem": "WHITEBOXX", "engine": KERNEL_ENGINE, "candidate": IDENTITY["commit"],
            "isTrue": None, "messageId": (envelope or {}).get("messageId")}
    if not isinstance(envelope, dict) or not isinstance(envelope.get("integrity"), dict):
        return dict(base, state="FAILED", why=["not a signed record"])
    body = {k: v for k, v in envelope.items() if k != "integrity"}
    if not F.verify_signature(publicKey, body, envelope["integrity"].get("signature", "")):
        return dict(base, state="FAILED", why=["the record is not what the product signed"])
    ref = WK_CEILING.make_reference(str(envelope.get("caller")), "EVIDENCE", digest(envelope.get("body")),
                                    label=str(envelope.get("purpose"))[:60], channel="MEDIATION")
    if not ref.get("ok"):
        return dict(base, state="FAILED", why=["KERNEL_REFUSED_REFERENCE: %s" % ref.get("why", ref.get("error"))])
    cur = WK.accept_claim({"reference_id": ref["reference"]["reference_id"], "source": str(envelope["caller"]),
                           "asserted_at": envelope.get("timestamp"), "valid_for_seconds": envelope.get("freshnessWindow"),
                           "domain_id": str(envelope["caller"])})
    state = {"CURRENT": "VERIFIED", "EXPIRED": "STALE"}.get(cur["currentness"], "INSUFFICIENT_EVIDENCE")
    return dict(base, state=state, currentness=cur["currentness"], reference=ref["reference"],
                verified=cur.get("verified", False))


H.serve({"hello": hello, "verify_claim": verify_claim, "verify_product_record": verify_product_record, "session_challenge": session_challenge, "session_confirm": session_confirm,
         "end_session": end_session, "read_gate": read_gate, "protected_challenge": protected_challenge,
         "protected_confirm": protected_confirm})
