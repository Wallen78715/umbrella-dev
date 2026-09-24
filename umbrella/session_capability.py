"""SESSION CAPABILITY (Founder ruling F-U7: bearer read sessions REJECTED).

    A SESSION ID IS AN IDENTIFIER. IT IS NOT AUTHORITY.

When a session opens, the WHITEBOXX adapter process creates a capability secret bound to principal, session,
workspace, scope, issue time and expiry. The secret is returned ONCE, to the requester, in the SESSION_OPENED
result. It is never written to the ledger; the ledger records only its capabilityId (a digest prefix).

Every READ and PROTECTED_ACTION_REQUEST then carries `sessionProof`: an HMAC-SHA256, under that secret, of the
request's binding -- messageId, correlationId, principal, session, capability, payloadDigest and timestamp. The
payload digest covers the workspace and every argument. The adapter recomputes the proof, checks the timestamp
window and capability expiry, and consumes the messageId, so:
  * a leaked session id alone reads nothing;
  * a captured proof cannot be reused for another request, payload or principal;
  * the exact same request cannot be replayed.
"""
import hashlib
import hmac

from .canonical import canonical

BINDING_FIELDS = ("messageId", "correlationId", "principal", "session", "capability", "payloadDigest", "timestamp")


def binding(env) -> dict:
    return {k: env.get(k) for k in BINDING_FIELDS}


def prove(secret_hex: str, env) -> str:
    return hmac.new(bytes.fromhex(secret_hex), canonical(binding(env)), hashlib.sha256).hexdigest()


def verify(secret_hex: str, bound: dict, proof) -> bool:
    if not isinstance(proof, str):
        return False
    want = hmac.new(bytes.fromhex(secret_hex), canonical({k: bound.get(k) for k in BINDING_FIELDS}),
                    hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, proof)


def capability_id(secret_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(secret_hex)).hexdigest()[:16]


def attach(env, secret_hex: str):
    """Client-side: add the proof to an envelope built with protocol.make()."""
    env["sessionProof"] = prove(secret_hex, env)
    return env
