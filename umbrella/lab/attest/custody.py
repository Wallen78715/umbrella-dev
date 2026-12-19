"""KEY CUSTODY. The evidence-signer registry (version 2) is a hash-chained list of events -- ADD, RETIRE, REVOKE --
each signed by a CUSTODY ROOT key whose key id is the out-of-band anchor. The signers in force are derived from the
chain event by event; an event not signed by the root, a broken or reordered chain, a key id that does not match its
public key, or (when pinned) a root or chain head that differs from the pin, all RAISE. Truncating the newest event
leaves a valid shorter chain: only a pinned head catches that.
ROOT ROTATION: a ROTATE_ROOT event, signed by the CURRENT root and countersigned by the NEW root (proof of possession),
hands custody to the new root; after it only the new root may sign events and a former root may never return. The
GENESIS root stays the out-of-band anchor for life. A pinned head means 'the chain must EXTEND this head' (a verifier's
last-seen head): it refuses truncation and forks while allowing growth."""
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import hashlib
import json

from . import signing as SG

OPS = ("ADD", "RETIRE", "REVOKE", "ROTATE_ROOT")


class CustodyError(ValueError):
    pass


def _h(ev):
    return hashlib.sha256(json.dumps(ev, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def new_registry(root_public_hex):
    return {"record": "KEY CUSTODY REGISTRY (version 2): a custody root signs every change; evidence keys sign evidence; public keys only",
            "version": 2, "root": {"keyId": SG.key_id(root_public_hex), "publicKey": root_public_hex}, "events": []}


def append(reg, op, key_id, root_key, public_key=None, at=None, reason=""):
    assert op in OPS
    prev = _h(reg["events"][-1]) if reg["events"] else "0" * 64
    ev = {"seq": len(reg["events"]) + 1, "prev": prev, "op": op, "keyId": key_id, "at": at or SG.now_iso(), "reason": reason, "signedAt": at or SG.now_iso()}
    if public_key:
        ev["publicKey"] = public_key
    reg["events"].append(SG.sign(ev, root_key))
    return reg


def rotate_root(reg, current_root_key, new_root_key, at=None, reason=""):
    """Hand custody to a new root: the event is countersigned by the NEW root over its body (proof of possession), then
    signed by the CURRENT root."""
    prev = _h(reg["events"][-1]) if reg["events"] else "0" * 64
    ev = {"seq": len(reg["events"]) + 1, "prev": prev, "op": "ROTATE_ROOT", "keyId": SG.key_id(new_root_key[1]), "publicKey": new_root_key[1],
          "at": at or SG.now_iso(), "reason": reason, "signedAt": at or SG.now_iso()}
    ev["newRootProof"] = new_root_key[0].sign(SG.canonical(ev)).hex()
    reg["events"].append(SG.sign(ev, current_root_key))
    return reg


def state(reg, pin=None):
    """(signers in force, head) -- or CustodyError naming the first break."""
    root = reg.get("root") or {}
    if SG.key_id(root.get("publicKey", "00")) != root.get("keyId"):
        raise CustodyError("ROOT_KEY_ID_MISMATCH")
    if pin and pin.get("rootKeyId") and pin["rootKeyId"] != root["keyId"]:
        raise CustodyError("ROOT_NOT_THE_PINNED_KEY: the registry's root is %s, the pinned root is %s" % (root["keyId"], pin["rootKeyId"]))
    current = {root["keyId"]: {"publicKey": root["publicKey"]}}             # the root in force; the genesis root first
    roots, signers, prev, hashes = [root["keyId"]], {}, "0" * 64, []
    for i, ev in enumerate(reg.get("events", []), 1):
        ok, why = SG.verify(ev, current)
        if not ok:
            raise CustodyError("EVENT_%d_NOT_SIGNED_BY_THE_ROOT (the root in force is %s): %s" % (i, roots[-1], why))
        if ev.get("seq") != i or ev.get("prev") != prev:
            raise CustodyError("CUSTODY_CHAIN_BROKEN at event %d" % i)
        prev = _h(ev); hashes.append(prev)
        op, kid = ev.get("op"), ev.get("keyId")
        if op == "ROTATE_ROOT":
            body = {k: v for k, v in ev.items() if k not in ("signature", "newRootProof")}
            try:
                Ed25519PublicKey.from_public_bytes(bytes.fromhex(ev["publicKey"])).verify(bytes.fromhex(ev.get("newRootProof", "")), SG.canonical(body))
            except (InvalidSignature, ValueError, KeyError):
                raise CustodyError("ROOT_ROTATION_WITHOUT_PROOF_OF_POSSESSION at event %d" % i)
            if SG.key_id(ev["publicKey"]) != kid:
                raise CustodyError("BAD_ROOT_ROTATION at event %d (key id mismatch)" % i)
            if kid in roots:
                raise CustodyError("FORMER_ROOT_RETURNS at event %d" % i)
            current = {kid: {"publicKey": ev["publicKey"]}}                  # custody passes: the old root signs nothing more
            roots.append(kid)
            continue
        if op == "ADD":
            if SG.key_id(ev.get("publicKey", "00")) != kid or kid in signers:
                raise CustodyError("BAD_ADD at event %d (key id mismatch or added twice)" % i)
            signers[kid] = {"publicKey": ev["publicKey"], "status": "ACTIVE", "since": ev["at"]}
        elif kid not in signers:
            raise CustodyError("UNKNOWN_KEY at event %d" % i)
        elif op == "RETIRE":
            if signers[kid]["status"] != "ACTIVE":
                raise CustodyError("RETIRE_OF_A_NON_ACTIVE_KEY at event %d" % i)
            signers[kid].update(status="RETIRED", retiredAt=ev["at"])
        elif op == "REVOKE":
            signers[kid].update(status="REVOKED", revokedAt=ev["at"])
        else:
            raise CustodyError("UNKNOWN_OP at event %d" % i)
    head = {"count": len(reg.get("events", [])), "head": prev}
    if pin and pin.get("head"):
        n, h = pin["head"]["count"], pin["head"]["head"]
        if len(hashes) < n or (n > 0 and hashes[n - 1] != h):          # the chain must EXTEND the pinned head: growth is allowed, truncation and forks are not
            raise CustodyError("CUSTODY_HEAD_NOT_THE_PINNED_HEAD: the chain (%d events) does not extend the pinned head (%d events, %s...)" % (len(hashes), n, h[:12]))
    return signers, dict(head, rootKeyId=root["keyId"], currentRootKeyId=roots[-1], roots=roots)


def reattest(rec, signers_before, key):
    """Re-attestation after a revocation: the record's content is re-verified by whoever calls this, then re-signed by an
    ACTIVE key; the original signature is kept as history inside the record, never as proof."""
    body = {k: v for k, v in rec.items() if k not in ("signature", "signedAt")}
    body["reattestation"] = {"previousSignature": rec.get("signature"), "previousSignedAt": rec.get("signedAt"), "at": SG.now_iso()}
    return SG.sign(body, key)
