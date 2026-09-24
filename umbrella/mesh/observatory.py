"""TRUST MESH OBSERVATORY -- read-only data for the future Founder cockpit (Phase F).

    THE VISUALISATION MAY NEVER BE MORE CONFIDENT THAN THE MACHINE.

Built from two things only: the federated evidence file (read, chain-verified, never written) and a Digital Twin
snapshot (a copy). It holds no Core, Fabric or Edge reference, so it cannot change policy, routes or nodes, and it
reports what the evidence holds -- never a stage the evidence does not contain. It carries no payloads because the
evidence holds none.
"""
import copy

from ..ledger import Ledger
from .evidence import MESH_EVENTS

TERMINAL = ("COMPLETE", "COMPLETE_DEGRADED", "REFUSED", "REJECTED", "UNAVAILABLE")


class Observatory:
    def __init__(self, evidence_path, twin):
        self._ledger = Ledger(evidence_path, event_types=MESH_EVENTS)   # verifies the chain; fails closed if broken
        self._twin = copy.deepcopy(twin)

    def _txn_events(self, txid):
        return [e for e in self._ledger.events(txid) if e["type"] == "TXN_STATE"]

    def transaction(self, txid):
        ev = self._txn_events(txid)
        if not ev:
            return None
        rec = next((e for e in ev if e["detail"]["state"] == "RECEIVED"), ev[0])
        first = rec["detail"]
        return {"transactionId": txid, "principal": rec["principal"], "sourceNode": first.get("sourceNode"),
                "destinationNode": first.get("destinationNode"), "operation": first.get("operation"),
                "capabilityId": first.get("capabilityId"), "payloadDigest": first.get("payloadDigest"),
                "timeline": [{"state": e["detail"]["state"], "at": e["system"], "time": e["at"],
                              "reasons": e["detail"].get("why")} for e in ev],
                "evidenceRefs": [e["hash"] for e in ev]}

    def explain(self, txid):
        t = self.transaction(txid)
        if t is None:
            return {"transactionId": txid, "decision": "UNKNOWN", "why": "no evidence of this transaction"}
        last = t["timeline"][-1]
        policy = next((e["detail"].get("policyVersion") for e in self._txn_events(txid)
                       if e["detail"]["state"] == "SOURCE_EDGE_AUTHORIZED"), None)
        decision = {"COMPLETE": "ALLOWED", "COMPLETE_DEGRADED": "ALLOWED_DEGRADED", "REFUSED": "DENIED", "REJECTED": "REJECTED",
                    "UNAVAILABLE": "NOT_COMPLETED", "FOUNDER_CONFIRMATION_REQUIRED": "WAITING_FOR_FOUNDER"
                    }.get(last["state"], "IN_PROGRESS")
        return {"transactionId": txid, "decision": decision, "gate": last["at"], "reasons": last["reasons"] or [],
                "route": [s["state"] for s in t["timeline"]], "principal": t["principal"],
                "capabilityId": t["capabilityId"], "policyVersion": policy,
                "from": t["sourceNode"], "to": t["destinationNode"], "operation": t["operation"]}

    def blocked(self):
        seen = []
        for e in self._ledger.events():
            if e["type"] == "TXN_STATE" and e["correlationId"] not in seen:
                seen.append(e["correlationId"])
        return [x for x in (self.explain(t) for t in seen) if x["decision"] in ("DENIED", "REJECTED", "NOT_COMPLETED")]

    def who_can_write(self, node_id):
        out = []
        for r in self._twin["routes"].values():
            if r["destination"] != node_id or r["state"] != "ACTIVE":
                continue
            ops = sorted(op for op, spec in r["operations"].items() if spec["kind"] == "WRITE")
            if ops:
                req = ("session capability + WHITEBOXX authorization + FOUNDER_CONFIRMATION_ENTERED; UMBRELLA_ENFORCED"
                       if node_id == "MIND" else
                       "Core-signed capability + FOUNDER_CONFIRMATION_ENTERED at the destination Edge")
                out.append({"source": r["source"], "route": r["route_id"], "operations": ops, "requires": req,
                            "sourceState": self._twin["nodes"][r["source"]]["state"]})
        return out

    def reach(self, node_id):
        return [{"destination": r["destination"], "route": r["route_id"], "operations": sorted(r["operations"]),
                 "destinationState": self._twin["nodes"][r["destination"]]["state"],
                 "usable": self._twin["nodes"][r["destination"]]["state"] == "CONNECTED"
                 and self._twin["nodes"][node_id]["state"] == "CONNECTED"}
                for r in self._twin["routes"].values() if r["source"] == node_id and r["state"] == "ACTIVE"]

    def export(self, generated_at, source):
        """Everything a cockpit may draw, and nothing it may not: every transaction exactly as the evidence holds it,
        every refusal, the graph snapshot. `source` names the code and run that produced the evidence."""
        seen = []
        for e in self._ledger.events():
            if e["type"] == "TXN_STATE" and e["correlationId"] not in seen:
                seen.append(e["correlationId"])
        head = self._ledger.events()[-1]["hash"] if self._ledger.events() else None
        return {"kind": "UMBRELLA TRUST MESH OBSERVATORY SNAPSHOT", "live": False, "generatedAt": generated_at,
                "source": source, "evidenceHead": head, "network": self.network(), "health": self.health(),
                "transactions": [dict(self.transaction(t), explanation=self.explain(t)) for t in seen],
                "blocked": self.blocked(),
                "writers": {n: self.who_can_write(n) for n in self._twin["nodes"]},
                "reach": {n: self.reach(n) for n in self._twin["nodes"]}}

    def health(self):
        """The last MEASURED state of the Core, every Edge and every route's last crossing. Nothing is inferred as
        healthy: no measurement means UNKNOWN."""
        snaps = [e for e in self._ledger.events() if e["type"] == "MESH_HEALTH"]
        if not snaps:
            return {"core": "UNKNOWN", "edges": {}, "routes": {}, "asOf": None}
        h = snaps[-1]["detail"]
        core = "CORE_ONLINE" if h["core"]["state"] == "CORE_ONLINE" else "CORE_UNAVAILABLE"
        edges = {n: {"state": e["state"],
                     "policy": "POLICY_CURRENT" if e.get("policyState") == "POLICY_CURRENT" else "POLICY_STALE"}
                 for n, e in h["edges"].items()}
        routes = {}
        for t in [self.transaction(x) for x in dict.fromkeys(e["correlationId"] for e in self._ledger.events()
                                                               if e["type"] == "TXN_STATE")]:
            last = t["timeline"][-1]
            why = " ".join(last["reasons"] or [])
            key = "%s->%s:%s" % (t["sourceNode"], t["destinationNode"], t["operation"])
            routes[key] = ("DEGRADED_READ_ACTIVE" if last["state"] == "COMPLETE_DEGRADED" else
                           "DEGRADED_WINDOW_EXPIRED" if "DEGRADED_WINDOW_EXPIRED" in why else
                           "WRITE_BLOCKED_NO_CORE" if "WRITE_BLOCKED_NO_CORE" in why else last["state"])
        return {"core": core, "edges": edges, "routes": routes, "asOf": h["measuredAt"]}

    def network(self):
        nodes = {k: {"presence": v["presence"], "state": v["state"], "type": v["node_type"], "edgeId": v.get("edge_id")}
                 for k, v in self._twin["nodes"].items()}
        routes = {k: {"from": v["source"], "to": v["destination"], "state": v["state"]}
                  for k, v in self._twin["routes"].items()}
        return {"nodes": nodes, "routes": routes, "policyVersion": self._twin["policyVersion"],
                "poweredBy": self._twin["poweredBy"], "authority": "NONE -- observation only",
                "evidenceChain": "VERIFIED" if self._ledger.verify() is None else "BROKEN"}
