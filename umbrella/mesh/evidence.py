"""FEDERATED EVIDENCE STORE -- owned by UMBRELLA (Founder ruling), never attributed to WHITEBOXX.

Hash-chained, fsynced, fail-closed on tampering (it is the proven Ledger with mesh event types). Records digests,
identities, references and states -- never payloads, capability secrets or private keys. Every transaction stage is
appended BEFORE the next stage runs, so a crash cannot erase the evidence that a protected action was attempted.
"""
from ..ledger import Ledger

MESH_EVENTS = ("CORE_CHANGE_PROPOSED", "CORE_CHANGE_COMMITTED", "CORE_CHANGE_REFUSED", "POLICY_ISSUED",
               "CAPABILITY_ISSUED", "EDGE_BOUND", "EDGE_REFUSED", "TXN_STATE", "CORE_STATUS", "MESH_HEALTH")


class MeshEvidence(Ledger):
    def __init__(self, path):
        super().__init__(path, event_types=MESH_EVENTS)

    def txn(self, txid, state, **detail):
        return self.append("TXN_STATE", correlation_id=txid, principal=detail.pop("principal", None),
                           system=detail.pop("at", None), detail=dict(detail, state=state))

    def transaction(self, txid):
        return [e["detail"]["state"] for e in self.events(txid) if e["type"] == "TXN_STATE"]
