"""SIGNED EVIDENCE. An evidence record (planted-fault results, a clean-room record, a hash reference, a package manifest)
carries an Ed25519 signature over its canonical form by a key REGISTERED in evidence/EVIDENCE-SIGNERS.json. The private
key never enters the repository: it is supplied through UMBRELLA2_EVIDENCE_KEY (a file path). These are TEST keys --
the production evidence key is NOT_CONFIGURED; whoever holds a key can still sign anything, which is why a production
key belongs on hardware (the WHITEBOXX trust bridge)."""
import hashlib
import json
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

REGISTRY = os.path.join("evidence", "EVIDENCE-SIGNERS.json")


def canonical(rec):
    return json.dumps({k: v for k, v in rec.items() if k != "signature"}, sort_keys=True, separators=(",", ":"), default=str).encode()


def key_id(pub_hex):
    return "EVK-" + hashlib.sha256(bytes.fromhex(pub_hex)).hexdigest()[:16]


def generate(path):
    k = Ed25519PrivateKey.generate()
    raw = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(raw.hex())
    return k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def load_private(path=None):
    path = path or os.environ.get("UMBRELLA2_EVIDENCE_KEY")
    if not path or not os.path.exists(path):
        return None, None
    with open(path) as f:
        k = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
    return k, k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sign(rec, key=None):
    """Sign with the key from UMBRELLA2_EVIDENCE_KEY (or the given (private, public_hex)); without a key, mark the record
    UNSIGNED -- it will not count as evidence anywhere. The signing time travels INSIDE the signed content (signedAt),
    so a key's validity window can be checked (key custody)."""
    priv, pub = key if key else load_private()
    if priv is None:
        return dict(rec, signature={"state": "UNSIGNED", "why": "no evidence key available (UMBRELLA2_EVIDENCE_KEY)"})
    body = dict(rec) if "signedAt" in rec else dict(rec, signedAt=now_iso())
    return dict(body, signature={"keyId": key_id(pub), "alg": "Ed25519", "sig": priv.sign(canonical(body)).hex()})


def registry(root, pin=None):
    """The evidence signers in force. A version-2 registry is a CUSTODY CHAIN signed by a root key and is derived event by
    event (any break raises); a version-1 registry is a plain map (the lab's original form)."""
    p = os.path.join(root, REGISTRY)
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        reg = json.load(f)
    if reg.get("version") == 2:
        from .custody import state
        return state(reg, pin)[0]
    return reg.get("signers", {})


def verify(rec, signers):
    """(True, keyId) or (False, reason). Unsigned, unknown key, bad signature and altered content are all refused."""
    s = rec.get("signature") if isinstance(rec, dict) else None
    if not isinstance(s, dict) or "sig" not in s:
        return False, "UNSIGNED"
    k = signers.get(s.get("keyId"))
    if k is None:
        return False, "UNKNOWN_SIGNER %s" % s.get("keyId")
    if key_id(k["publicKey"]) != s["keyId"]:
        return False, "REGISTRY_MISMATCH"
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(k["publicKey"])).verify(bytes.fromhex(s["sig"]), canonical(rec))
    except (InvalidSignature, ValueError):
        return False, "BAD_SIGNATURE (the record was altered or signed by another key)"
    status, at = k.get("status", "ACTIVE"), rec.get("signedAt")
    if status == "REVOKED":                                                  # a compromised key can backdate: nothing it signed stands
        return False, "REVOKED_KEY %s (revoked %s): every signature by it is refused -- re-attest what it signed" % (s["keyId"], k.get("revokedAt"))
    if status == "RETIRED" and (at is None or at >= k["retiredAt"]):
        return False, "RETIRED_KEY %s signed %s, at or after its retirement %s (or undated)" % (s["keyId"], at, k["retiredAt"])
    if at is not None and k.get("since") and at < k["since"]:
        return False, "SIGNED_BEFORE_THE_KEY_WAS_ADDED (%s < %s)" % (at, k["since"])
    return True, s["keyId"]


def register(root, pub_hex, kind="TEST_KEY (the production evidence key is NOT_CONFIGURED)"):
    p = os.path.join(root, REGISTRY)
    reg = {"record": "EVIDENCE SIGNERS -- public keys only; private keys never enter the repository", "signers": registry(root)}
    reg["signers"][key_id(pub_hex)] = {"publicKey": pub_hex, "kind": kind, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "status": "ACTIVE"}
    with open(p, "w") as f:
        json.dump(reg, f, indent=1)
    return key_id(pub_hex)
