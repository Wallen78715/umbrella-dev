"""FOUNDER CONFIRMATION CHANNEL.

    A METHOD CALL IS NOT A HUMAN ACT.

WHITEBOXX's frozen AuthorityEnvelope.confirm_by_human() sets a boolean, and the frozen code itself calls it in
three places. Across the UMBRELLA trust boundary that flag is therefore NOT evidence that anyone confirmed anything.

This channel supplies the evidence instead:

  * The adapter process that owns WHITEBOXX issues a CHALLENGE bound to the exact action, target, principal,
    WHITEBOXX session, workspace, scope, payload digest, a fresh nonce, an issue time and an expiry.
  * The Founder signs the challenge's canonical bytes with an Ed25519 private key. UMBRELLA never holds that key:
    it holds only the public key, so UMBRELLA cannot produce a confirmation on the Founder's behalf.
  * The adapter verifies the signature against ITS OWN stored copy of the challenge (a challenge body sent back by
    a caller is never trusted), checks expiry, and consumes the nonce. Only then does it call confirm_by_human().

WHAT THIS PROVES, AND NO MORE: the holder of the Founder key signed this exact challenge. It does not prove human
presence. The honest status is FOUNDER_CONFIRMATION_ENTERED -- never HUMAN_VERIFIED or HUMAN_PROVEN -- until
independent hardware-backed confirmation exists.
"""
import hashlib
import os

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical

CONFIRMATION_STATUS = "FOUNDER_CONFIRMATION_ENTERED"
FORBIDDEN_STATUS_WORDS = ("HUMAN_VERIFIED", "HUMAN_PROVEN", "HARDWARE_AUTHENTICATED", "HUMAN_PRESENCE_PROVEN")
CEILING = ("confirmation entered through the Founder channel: the holder of the Founder key signed this exact "
           "challenge. Human presence is not proven.")

CHALLENGE_FIELDS = ("kind", "challengeId", "nonce", "principal", "session", "workspace", "action", "target",
                    "scope", "payloadDigest", "issuedAt", "expiresAt", "protocol")


def key_id(public_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:16]


def generate_keypair(private_path: str) -> str:
    """Create a Founder key. The private key is written with mode 0600 and never read by UMBRELLA."""
    sk = Ed25519PrivateKey.generate()
    raw = sk.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(raw.hex())
    return public_hex_of(private_path)


def public_hex_of(private_path: str) -> str:
    with open(private_path) as f:
        sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
    return sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sign_challenge(private_path: str, challenge: dict) -> dict:
    """The FOUNDER's tool. Runs on the Founder's side with the Founder's key; UMBRELLA code never calls it."""
    with open(private_path) as f:
        sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
    pub = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return {"challengeId": challenge["challengeId"], "signer": key_id(pub),
            "signature": sk.sign(canonical(challenge)).hex()}


def verify_signature(public_hex: str, challenge: dict, signature_hex: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(bytes.fromhex(signature_hex),
                                                                             canonical(challenge))
        return True
    except (InvalidSignature, ValueError):
        return False
