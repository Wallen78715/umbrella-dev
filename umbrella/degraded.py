"""DEGRADED MIND MODE -- Founder ruling R-02-004 (Order 02 §006-§007).

When WHITEBOXX is unavailable, MIND may still reason. What cannot be had without WHITEBOXX is its session check, so a
degraded read is authenticated differently: the FOUNDER signs the exact request. Umbrella holds only the Founder's
PUBLIC key. The answer is labelled UNVERIFIED_ADVISORY, carries its own outcome (ANSWERED_UNVERIFIED), and never
unlocks anything that depends on verification -- protected actions still require WHITEBOXX.
"""
import time

from . import founder as F

DEGRADED_TTL = 120.0            # a signed degraded read is usable for two minutes


def signed_body(env, issued_at):
    """Exactly what the Founder signs: this message, this principal, this capability, this payload, this moment."""
    return {"purpose": "DEGRADED_READ", "messageId": env["messageId"], "principal": env["principal"],
            "capability": env["capability"], "issuedAt": issued_at,
            "payload": {k: v for k, v in env["payload"].items() if k != "degradedAuthorization"}}


def refusal(env, *, whiteboxx_state, whiteboxx_killed, founder_public_key, founder_principal, now=None):
    """Every reason this degraded read may not proceed. Empty means it may."""
    now = time.time() if now is None else now
    if whiteboxx_state == "CONNECTED":
        return ["DEGRADED_MODE_NOT_ACTIVE: WHITEBOXX is available; reads go through its session gate"]
    if whiteboxx_killed:
        return ["DEGRADED_MODE_REFUSED: WHITEBOXX's bridge is KILLED by an operator; degraded mode never loosens a "
                "kill switch"]
    if not founder_public_key:
        return ["DEGRADED_MODE_UNAVAILABLE: FOUNDER_SIGNING_KEY NOT_CONFIGURED"]
    if env["principal"] != founder_principal:
        return ["DEGRADED_MODE_REFUSED: only the Founder may read while WHITEBOXX is down"]
    if env["capability"] != "mind.ask":
        return ["DEGRADED_MODE_REFUSED: degraded mode serves mind.ask only"]
    auth = env["payload"].get("degradedAuthorization")
    issued = auth.get("issuedAt") if isinstance(auth, dict) else None
    if not isinstance(issued, (int, float)) or isinstance(issued, bool) or not isinstance(auth.get("signature"), str):
        return ["DEGRADED_AUTHORIZATION_MALFORMED"]
    if now - issued > DEGRADED_TTL or issued - now > 5:
        return ["DEGRADED_AUTHORIZATION_STALE: signed %.0f s ago; usable for %.0f s" % (now - issued, DEGRADED_TTL)]
    if not F.verify_signature(founder_public_key, signed_body(env, issued), auth["signature"]):
        return ["DEGRADED_AUTHORIZATION_INVALID: not signed by the Founder for exactly this request"]
    return []
