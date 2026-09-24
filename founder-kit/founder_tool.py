#!/usr/bin/env python3
"""FOUNDER KEY KIT -- runs on the FOUNDER'S OWN DEVICE. It never needs Umbrella, a network, or anyone else's code.

  python3 founder_tool.py keygen   <folder>           make your key pair (refuses to overwrite an existing key)
  python3 founder_tool.py show     <folder>           print your public key and its fingerprint (safe to share)
  python3 founder_tool.py sign     <folder> <file>    sign a challenge, decision or degraded-read file Umbrella gave you

The PRIVATE key never leaves <folder>. Only the public key and the signatures this tool prints are ever shared.
Needs Python 3 and the `cryptography` package.
"""
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEY_FILE = "founder.key"


def canonical(obj):
    """Byte-for-byte the canonical form Umbrella verifies against (umbrella/canonical.py)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def key_id(public_hex):
    """Byte-for-byte Umbrella's key_id (umbrella/founder.py)."""
    return hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:16]


def fingerprint(public_hex):
    """A short form to READ ALOUD or compare by eye: 4 groups of 4 hex characters."""
    h = hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:16].upper()
    return " ".join(h[i:i + 4] for i in range(0, 16, 4))


def _load(folder):
    with open(os.path.join(folder, KEY_FILE)) as f:
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))


def _public(sk):
    return sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def keygen(folder):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, KEY_FILE)
    if os.path.exists(path):
        raise SystemExit("REFUSED: %s already exists. A Founder key is never silently replaced." % path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                           serialization.NoEncryption()).hex())
    return show(folder)


def show(folder):
    pub = _public(_load(folder))
    return {"publicKey": pub, "keyId": key_id(pub), "fingerprint": fingerprint(pub)}


def sign(folder, doc):
    """A challenge ({"challengeId": ...}) or a decision ({"decisionId": ...} or {"decision": {...}})."""
    sk = _load(folder)
    pub = _public(sk)
    if isinstance(doc, dict) and "challengeId" in doc:
        return {"challengeId": doc["challengeId"], "signer": key_id(pub), "signature": sk.sign(canonical(doc)).hex()}
    if isinstance(doc, dict) and doc.get("purpose") == "DEGRADED_READ" and "messageId" in doc:
        # a read while WHITEBOXX is down (Founder ruling R-02-004): Umbrella hands you exactly this body
        return {"issuedAt": doc["issuedAt"], "signature": sk.sign(canonical(doc)).hex()}
    d = doc.get("decision") if isinstance(doc, dict) and isinstance(doc.get("decision"), dict) else doc
    if not isinstance(d, dict) or "decisionId" not in d:
        raise SystemExit("REFUSED: this file is neither a challenge nor a decision; nothing was signed.")
    return {"decision": d, "signature": sk.sign(canonical(d)).hex()}


def main(argv):
    if len(argv) < 3 or argv[1] not in ("keygen", "show", "sign"):
        raise SystemExit(__doc__)
    if argv[1] == "keygen":
        out = keygen(argv[2])
    elif argv[1] == "show":
        out = show(argv[2])
    else:
        with open(argv[3]) as f:
            out = sign(argv[2], json.load(f))
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    main(sys.argv)
