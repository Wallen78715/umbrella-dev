"""CROSS-SYSTEM CLAIMS -- the versioned, signed envelope in which one system's output travels to another's verdict.

A claim carries a REFERENCE to an answer (its digest, a bounded label, who produced it, when, for how long it is
meant to hold) and never the answer itself. UMBRELLA signs it with its own bridge key. What that signature proves:
UMBRELLA carried this exact result digest from the producing system's worker. It does NOT prove the producer is
right, and nobody downstream may read it as such.
"""
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .canonical import canonical, digest

CLAIM_VERSION = "1.0.0"
CLAIM_FIELDS = ("claimVersion", "claimId", "producer", "producerCandidate", "operation", "resultDigest", "label",
                "assertedAt", "validForSeconds", "assertedOrigin", "correlationId", "requestedBy", "carrier",
                "carrierAttests", "carrierSignature")
CARRIER_ATTESTS = ("UMBRELLA carried this exact result digest from the producing worker; "
                   "it does not attest that the producer is right")
LABEL_MAX = 60


def _key(path):
    if not os.path.exists(path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(Ed25519PrivateKey.generate().private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex())
    with open(path) as f:
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))


def bridge_public_key(path):
    return _key(path).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def make_claim(system_result, *, correlation_id, principal, valid_for, key_path, asserted_at, asserted_origin=None):
    out = system_result.get("output") if isinstance(system_result.get("output"), dict) else {}
    label = ("%s %s" % (system_result["operation"], out.get("intent") or "")).strip()[:LABEL_MAX]
    body = {"claimVersion": CLAIM_VERSION, "producer": system_result["system"],
            "producerCandidate": system_result["candidate"], "operation": system_result["operation"],
            "resultDigest": system_result["resultDigest"], "label": label, "assertedAt": asserted_at,
            "validForSeconds": valid_for, "assertedOrigin": asserted_origin, "correlationId": correlation_id,
            "requestedBy": principal, "carrier": "UMBRELLA", "carrierAttests": CARRIER_ATTESTS}
    body["claimId"] = "CLM-" + digest(body)[:24]
    body["carrierSignature"] = _key(key_path).sign(canonical(body)).hex()
    return body
