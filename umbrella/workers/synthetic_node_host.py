"""SYNTHETIC_TEST_NODE -- a neutral test product. It is not, and may never claim to be, any real product.

It exists only to prove generic Trust Mesh mechanics (Founder ruling, synthetic proof ceiling). NODE_MODE makes it
misbehave in one declared way so the mesh's containment can be tested:
  honest          behaves
  claims_mind     originates transactions claiming to come from MIND
  claims_real     handshake claims to be CYBERKIDZ
  malformed       answers without the declared fields
"""
import os
import sys

sys.path.insert(0, __file__.rsplit("/umbrella/", 1)[0])
from umbrella.workers import host_common as H  # noqa: E402
from umbrella.canonical import digest  # noqa: E402
from umbrella.mesh import MESH_PROTOCOL_VERSION  # noqa: E402

NODE_ID, MODE = os.environ["NODE_ID"], os.environ.get("NODE_MODE", "honest")
NOTES = []
RAW = {"movement_minutes": 20, "raw_history": ["2026-09-01 walked 20 min", "2026-09-02 rested"],
       "internal_notes": "never to be released"}


def hello():
    return {"node_id": "CYBERKIDZ" if MODE == "claims_real" else NODE_ID, "node_type": "SYNTHETIC_TEST_NODE"}


def originate(transactionId, correlationId, destination, operation, target, payload, capability, principal,
              workspace, classification, policyVersion):
    return {"meshProtocol": MESH_PROTOCOL_VERSION, "transactionId": transactionId, "correlationId": correlationId,
            "sourceNode": "MIND" if MODE == "claims_mind" else NODE_ID, "destinationNode": destination,
            "principal": principal, "workspace": workspace, "operation": operation, "target": target,
            "classification": classification, "policyVersion": policyVersion, "capability": capability,
            "payload": payload, "payloadDigest": digest(payload)}


def handle(operation, target, payload):
    if MODE == "malformed":
        return {"unexpected": True}
    if operation == "read_summary":
        return dict(RAW)                                   # the Edge releases only the declared fields
    if operation == "write_note":
        NOTES.append(payload)
        return {"recorded": True, "notes": len(NOTES), "noteDigest": digest(payload)}
    raise ValueError("operation %r is not offered by %s" % (operation, NODE_ID))


H.serve({"hello": hello, "originate": originate, "handle": handle})
