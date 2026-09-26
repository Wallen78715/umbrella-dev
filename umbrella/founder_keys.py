"""FOUNDER KEY INTEGRATION POINT (ruling R-03-003): which public key may speak for the Founder, and until when.

docs/founder/FOUNDER-PUBLIC-KEY.json holds the Founder's public keys as HUMAN_RECORD entries:
  ACTIVE   -- verifies decisions
  RETIRED  -- the key was LOST: decisions it signed before `until` stay valid; none after
  REVOKED  -- the key may be COMPROMISED: nothing it signs is accepted any more, whatever date the decision claims,
              because a thief can backdate `issuedAt`; decisions recorded before revocation are reviewed by the Founder
No file, or no ACTIVE key: NOT_CONFIGURED. A key once REVOKED can never become ACTIVE again.
"""
import json
import os
import time

from .federation.decision import verify_decision

STATES = ("ACTIVE", "RETIRED", "REVOKED", "DEV_INTEGRATION")
MODES = ("production", "integration")      # a DEV_INTEGRATION key speaks ONLY in integration mode


class KeyRegistryError(ValueError):
    pass


def load(path, mode="production"):
    if mode not in MODES:
        raise KeyRegistryError("undeclared mode %r" % mode)
    if not os.path.exists(path):
        return {"status": "NOT_CONFIGURED", "keys": [], "mode": mode}
    with open(path) as f:
        reg = json.load(f)
    revoked = set()
    for k in reg.get("keys", []):
        if k.get("state") not in STATES or not k.get("publicKey") or not k.get("source"):
            raise KeyRegistryError("every key needs a state, a public key and its human source")
        if k["state"] == "REVOKED":
            revoked.add(k["publicKey"])
    for k in reg["keys"]:
        if k["state"] in ("ACTIVE", "DEV_INTEGRATION") and k["publicKey"] in revoked:
            raise KeyRegistryError("a revoked key can never become active again")
    speaking = ("ACTIVE",) if mode == "production" else ("ACTIVE", "DEV_INTEGRATION")
    reg["mode"] = mode
    reg["status"] = "CONFIGURED" if any(k["state"] in speaking for k in reg["keys"]) else "NOT_CONFIGURED"
    return reg


def verify(reg, decision, scope, now=None):
    """[] if some key may speak for the Founder for this decision now; otherwise every reason it may not."""
    now = time.time() if now is None else now
    if reg["status"] == "NOT_CONFIGURED" and not reg["keys"]:
        return ["FOUNDER_KEY_NOT_CONFIGURED"]
    reasons = []
    for k in reg["keys"]:
        why = verify_decision(decision, k["publicKey"], scope, now=now)
        if why:
            continue                                                   # not signed by this key (or out of scope)
        if k["state"] == "ACTIVE":
            return []
        if k["state"] == "DEV_INTEGRATION":
            if reg.get("mode") == "integration":
                return []
            reasons.append("KEY_DEV_ONLY: a development key never speaks for the Founder in production")
            continue
        if k["state"] == "RETIRED" and decision["decision"]["issuedAt"] < k["until"]:
            return []                                                   # a lost key's earlier decisions stand
        reasons.append("KEY_%s" % k["state"])                            # retired after `until`, or revoked: never
    return reasons or ["NOT_SIGNED_BY_ANY_FOUNDER_KEY"]
