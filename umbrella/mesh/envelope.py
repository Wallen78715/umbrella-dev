"""TRUST MESH TRANSACTION ENVELOPE, mesh protocol 1.0.0 (implements docs/trust-mesh/ENVELOPE-SCHEMA.json's core).
Strict: every field declared, typed, and nothing else. Authority, confirmation and result fields are outbound-only."""
from ..canonical import digest
from . import MESH_PROTOCOL_VERSION

FIELDS = {"meshProtocol": str, "transactionId": str, "correlationId": str, "sourceNode": str,
          "destinationNode": str, "principal": str, "workspace": str, "operation": str, "target": str,
          "classification": str, "policyVersion": int, "capability": dict, "payload": dict, "payloadDigest": str}


def validate(txn):
    if not isinstance(txn, dict):
        return ["envelope is not an object"]
    v = ["undeclared field %r" % k for k in sorted(set(txn) - set(FIELDS))]
    v += ["missing or mistyped %s" % k for k, t in FIELDS.items()
          if k not in txn or isinstance(txn[k], bool) or not isinstance(txn[k], t)]
    if v:
        return v
    if txn["meshProtocol"] != MESH_PROTOCOL_VERSION:
        v.append("MESH_PROTOCOL_UNSUPPORTED: %r" % txn["meshProtocol"])
    if not txn["transactionId"].startswith("UBR-"):
        v.append("transactionId must be a UBR- identifier")
    if txn["payloadDigest"] != digest(txn["payload"]):
        v.append("PAYLOAD_DIGEST_MISMATCH")
    return v
