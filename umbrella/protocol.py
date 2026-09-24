"""UMBRELLA CANONICAL PROTOCOL -- one versioned envelope for everything that crosses into UMBRELLA.

Every field is justified by a rule UMBRELLA enforces; a field with no enforcing rule is not in the envelope.

    protocolVersion   version pinning: a mismatch is refused, never negotiated down
    messageId         replay protection: a messageId is accepted once, ever (ledger-backed)
    correlationId     ties every message of one mission together
    causationId       the messageId this message responds to (null for a first message)
    timestamp         when the sender says it sent it; recorded, never trusted for authority
    sourceSystem      who is speaking; INBOUND messages may only come from the Founder channel or a client
    destinationSystem always UMBRELLA for inbound traffic; UMBRELLA routes, the sender does not
    messageType       one of the declared types below; anything else is rejected
    principal         the claimed principal; authority is established by WHITEBOXX, never by this claim
    session           the WHITEBOXX session IDENTIFIER, where one is required -- never authority by itself
    sessionProof      HMAC of the request binding under the session capability (umbrella/session_capability.py)
    capability        the manifest capability being requested; unknown capabilities are refused
    payload           the request body
    payloadDigest     sha256 of the canonical payload; binds the Founder confirmation to exact bytes

There is deliberately NO authority, approval, result or truth field in an inbound envelope. Those are produced by
the systems that own them and can never be supplied by a caller.
"""
import time
import uuid

from .canonical import digest

PROTOCOL_VERSION = "1.1.0"   # 1.1.0: sessionProof (Founder ruling F-U7); 1.0.0 is refused

INBOUND_TYPES = ("SESSION_OPEN_REQUEST", "SESSION_OPEN_CONFIRM", "REASONING_REQUEST",
                 "PROTECTED_ACTION_REQUEST", "PROTECTED_ACTION_CONFIRM", "HEALTH_REQUEST", "CAPABILITY_REQUEST")
OUTBOUND_TYPES = ("RESULT", "CHALLENGE")
INBOUND_SOURCES = ("FOUNDER_CHANNEL", "CLIENT")

FIELDS = {
    "protocolVersion": str, "messageId": str, "correlationId": str, "causationId": (str, type(None)),
    "timestamp": (int, float), "sourceSystem": str, "destinationSystem": str, "messageType": str,
    "principal": str, "session": (str, type(None)), "sessionProof": (str, type(None)),
    "capability": (str, type(None)),
    "payload": dict, "payloadDigest": str,
}


class MalformedMessage(ValueError):
    pass


def validate_inbound(env) -> list:
    """Every reason this envelope is not an acceptable inbound message. Empty list means acceptable."""
    if not isinstance(env, dict):
        return ["envelope is not an object"]
    v = []
    for k in sorted(set(env) - set(FIELDS)):
        v.append(f"undeclared field {k!r}; the protocol has no room for it")
    for k, t in FIELDS.items():
        if k not in env:
            v.append(f"missing {k}")
        elif isinstance(env[k], bool) or not isinstance(env[k], t):
            v.append(f"{k} has the wrong type")
    if v:
        return v
    if env["protocolVersion"] != PROTOCOL_VERSION:
        v.append(f"protocolVersion {env['protocolVersion']!r} is not {PROTOCOL_VERSION!r}; no negotiation")
    if env["messageType"] in OUTBOUND_TYPES:
        v.append(f"{env['messageType']} is produced by UMBRELLA's adapters and is never accepted as input")
    elif env["messageType"] not in INBOUND_TYPES:
        v.append(f"messageType {env['messageType']!r} is not declared")
    if env["sourceSystem"] not in INBOUND_SOURCES:
        v.append(f"sourceSystem {env['sourceSystem']!r} may not send inbound messages "
                 f"(system results are produced by adapters, never received)")
    if env["destinationSystem"] != "UMBRELLA":
        v.append("destinationSystem must be UMBRELLA; the caller does not choose the route")
    if not env["messageId"] or not env["correlationId"] or not env["principal"]:
        v.append("messageId, correlationId and principal must be non-empty")
    if env["payloadDigest"] != digest(env["payload"]):
        v.append("payloadDigest does not match the payload")
    return v


def make(message_type, principal, payload, *, source="CLIENT", session=None, capability=None,
         correlation_id=None, causation_id=None, message_id=None):
    return {"protocolVersion": PROTOCOL_VERSION, "messageId": message_id or uuid.uuid4().hex,
            "correlationId": correlation_id or uuid.uuid4().hex, "causationId": causation_id,
            "timestamp": time.time(), "sourceSystem": source, "destinationSystem": "UMBRELLA",
            "messageType": message_type, "principal": principal, "session": session, "sessionProof": None,
            "capability": capability, "payload": payload, "payloadDigest": digest(payload)}
