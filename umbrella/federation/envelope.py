"""FEDERATION ENVELOPE (§005) -- every inter-brain message, signed by its sender's own key.

Strict: every field declared, nothing else. The sender's identity is established by its signature against the key
registered for that participant -- a caller ID in the JSON is only a claim (§036). The envelope's truth state must be
one the sender's role may originate. Nonces are consumed per recipient in a file, so replay protection SURVIVES A
RESTART (§014). Future-dated envelopes are quarantined; stale ones are refused as current (§015).
"""
import json
import os
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .. import founder as F
from ..canonical import canonical
from . import FEDERATION_SCHEMA
from .truth import may_emit, freshness

FIELDS = ("schemaVersion", "messageId", "caller", "target", "purpose", "requestType", "timestamp",
          "freshnessWindow", "provenance", "truthState", "authorityCeiling", "correlationId", "nonce", "responseTo",
          "capabilityVersion", "body", "failureSemantics", "integrity")
FAILURES = ("TIMEOUT", "UNAVAILABLE", "UNAUTHORIZED", "MALFORMED", "VERSION_MISMATCH", "STALE", "REPLAY",
            "FAILED_INTEGRITY", "UNKNOWN_CAPABILITY", "INTERNAL_ERROR", "QUARANTINED_FUTURE")


class Participant:
    """A federation member's signing identity. The private key never leaves the object that holds it."""

    def __init__(self, pid, role, key_path):
        if not os.path.exists(key_path):
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(Ed25519PrivateKey.generate().private_bytes(
                    serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex())
        with open(key_path) as f:
            self._sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
        self.pid, self.role = pid, role
        self.public_key = self._sk.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw).hex()

    def seal(self, env):
        body = {k: v for k, v in env.items() if k != "integrity"}
        return dict(body, integrity={"alg": "Ed25519", "signer": self.pid,
                                     "signature": self._sk.sign(canonical(body)).hex()})


def make(sender, *, target, purpose, request_type, body, truth_state, correlation_id, nonce, provenance=(),
         freshness_window=300.0, authority_ceiling="ADVISORY", response_to=None, message_id=None, timestamp=None):
    env = {"schemaVersion": FEDERATION_SCHEMA, "messageId": message_id or ("FED-" + os.urandom(12).hex()),
           "caller": sender.pid, "target": target, "purpose": purpose, "requestType": request_type,
           "timestamp": time.time() if timestamp is None else timestamp, "freshnessWindow": freshness_window,
           "provenance": list(provenance), "truthState": truth_state, "authorityCeiling": authority_ceiling,
           "correlationId": correlation_id, "nonce": nonce, "responseTo": response_to, "capabilityVersion": "1",
           "body": body, "failureSemantics": list(FAILURES), "integrity": None}
    return sender.seal(env)


class Recipient:
    """Validates what arrives for one participant, and remembers every nonce it has accepted -- on disk."""

    def __init__(self, pid, registry, state_dir):
        self.pid, self.registry = pid, registry            # registry: pid -> {"role", "publicKey"}
        os.makedirs(state_dir, exist_ok=True)
        self._nonce_file = os.path.join(state_dir, "federation-nonces-%s.jsonl" % pid)
        self._seen = set()
        if os.path.exists(self._nonce_file):
            with open(self._nonce_file) as f:
                self._seen = {json.loads(ln)["key"] for ln in f if ln.strip()}

    def accept(self, env, now=None):
        """(failure codes, envelope). An empty list means accepted; the nonce is then consumed durably."""
        now = time.time() if now is None else now
        if not isinstance(env, dict) or set(env) != set(FIELDS):
            return ["MALFORMED"], None
        if str(env["schemaVersion"]).split(".")[0] != FEDERATION_SCHEMA.split(".")[0]:
            return ["VERSION_MISMATCH"], None
        sender = self.registry.get(env["caller"])
        integ = env["integrity"] if isinstance(env["integrity"], dict) else {}
        if sender is None or integ.get("signer") != env["caller"] or not F.verify_signature(
                sender["publicKey"], {k: v for k, v in env.items() if k != "integrity"}, integ.get("signature", "")):
            return ["FAILED_INTEGRITY"], None
        if env["target"] != self.pid:
            return ["UNAUTHORIZED"], None
        if env["truthState"] is not None and not may_emit(sender["role"], env["truthState"]):
            return ["UNAUTHORIZED"], None
        f = freshness(env["timestamp"], env["freshnessWindow"], now)
        if f == "QUARANTINED_FUTURE":
            return ["QUARANTINED_FUTURE"], None
        if f in ("STALE", "UNKNOWN_TIMESTAMP"):
            return ["STALE"], None
        key = "%s|%s" % (env["caller"], env["nonce"])
        if key in self._seen:
            return ["REPLAY"], None
        with open(self._nonce_file, "a") as fh:
            fh.write(json.dumps({"key": key}) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self._seen.add(key)
        return [], env
