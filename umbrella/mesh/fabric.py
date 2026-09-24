"""UMBRELLA TRUST FABRIC -- the data plane.

A transaction travels: source node -> source Edge (outbound) -> Fabric -> destination Edge (inbound) -> destination
node, and back. The Trust Core is not on this path: it only signed the policy and capability beforehand.

Every stage is appended to UMBRELLA's federated evidence store BEFORE the next stage runs, and the states a result
reports are read back from that store -- a result cannot claim a stage the evidence does not hold.

The Fabric never decides: the Edges decide. The only path to a node's `handle` operation is the destination Edge's
delivery callback (`_on_edge_callback`), mirroring the MIND write gateway.
"""
import os
import time
import uuid

from .. import manifests as M
from ..canonical import digest
from ..rpc import Worker, WorkerUnavailable, WorkerProtocolError
from . import POWERED_BY
from .core_client import CoreUnavailable
from .envelope import validate
from .evidence import MeshEvidence

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGE_HOST = os.path.join(HERE, "workers", "edge_host.py")
NODE_HOST = os.path.join(HERE, "workers", "synthetic_node_host.py")
OUTCOMES = ("COMPLETE", "COMPLETE_DEGRADED", "REFUSED", "FOUNDER_CONFIRMATION_REQUIRED", "UNAVAILABLE", "REJECTED",
            "FAILED")


class _NodeWorker:
    """A product process. `handle` is reachable only while its own Edge is delivering to it."""

    def __init__(self, worker):
        self.worker, self._delivering = worker, False

    def call(self, op, args=None):
        if op == "handle" and not self._delivering:
            raise PermissionError("a node is reachable only through its destination Edge's delivery")
        return self.worker.call(op, args)


class Fabric:
    def __init__(self, core, state_dir, *, wbx_root, founder_public_key, edge_challenge_ttl=120.0):
        self.core, self.dir, self.wbx_root = core, state_dir, wbx_root
        # UMBRELLA's federated DATA-PLANE evidence. The Core process keeps its own control-plane evidence: two
        # processes never append to one hash chain.
        self.evidence = MeshEvidence(os.path.join(state_dir, "mesh-evidence.jsonl"))
        self.core_public_key = core.public_key   # pinned once: an Edge can be (re)started while the Core is down
        self.core_state, self.core_since = "CORE_ONLINE", None
        self.founder_pub, self.edge_challenge_ttl = founder_public_key, edge_challenge_ttl
        self.edges, self.nodes, self._pending = {}, {}, {}
        self._confirming = None
        os.makedirs(state_dir, exist_ok=True)

    # ------------------------------------------------------------------------------------------ attach / policy
    def _start_edge(self, node_id):
        edge_id = "UMBRELLA-EDGE-" + node_id
        edge = Worker(EDGE_HOST, {"UMBRELLA_WBX_ROOT": self.wbx_root, "EDGE_ID": edge_id, "EDGE_NODE": node_id,
                                  "EDGE_STATE": os.path.join(self.dir, "edges", edge_id),
                                  "CORE_PUBLIC_KEY": self.core_public_key, "FOUNDER_PUBLIC_KEY": self.founder_pub,
                                  "EDGE_CHALLENGE_TTL": str(self.edge_challenge_ttl)})
        return edge_id, edge, edge.call("hello")[0]

    def attach_synthetic(self, node_id, mode="honest"):
        """Start the node and its Edge, verify both handshakes, and return the Founder change that would connect
        them. Nothing is connected until the Founder commits that change."""
        node = Worker(NODE_HOST, {"NODE_ID": node_id, "NODE_MODE": mode})
        node_hello, _ = node.call("hello")
        edge_id, edge, edge_hello = self._start_edge(node_id)
        pin = M.WHITEBOXX_MANIFEST["candidateIdentity"]
        b = edge_hello["backbone"]
        if (b["commit"], b["tree"], b["tracked_changes"]) != (pin["commit"], pin["tree"], 0):
            node.stop()
            edge.stop()
            self.evidence.append("EDGE_REFUSED", correlation_id=edge_id,
                                      detail={"why": "WHITEBOXX backbone identity does not match the pin"})
            raise RuntimeError("Edge %s is not powered by the pinned WHITEBOXX backbone" % edge_id)
        self.nodes[node_id], self.edges[node_id] = _NodeWorker(node), edge
        self.evidence.append("EDGE_BOUND", correlation_id=edge_id,
                                  detail={"nodeId": node_id, "poweredBy": POWERED_BY, "backbone": b["commit"]})
        return {"kind": "CONNECT_NODE", "node_id": node_id, "edge_id": edge_id, "edge_key": edge_hello["edgeKey"],
                "identity": node_hello}

    def restart_edge(self, node_id):
        """An Edge restarted with a NEW signing key (its private key never leaves its process). Its replay and
        usage records persist on disk. Peers refuse it until the Founder confirms the returned REBIND_EDGE change."""
        old = self.edges.pop(node_id)
        old.stop()
        edge_id, edge, edge_hello = self._start_edge(node_id)
        self.edges[node_id] = edge
        node_hello, _ = self.nodes[node_id].worker.call("hello")
        self.evidence.append("EDGE_BOUND", correlation_id=edge_id,
                             detail={"nodeId": node_id, "restart": True, "poweredBy": POWERED_BY})
        return {"kind": "REBIND_EDGE", "node_id": node_id, "edge_key": edge_hello["edgeKey"], "identity": node_hello}

    def _core_down(self, why):
        """The Core could not be reached. Tell every Edge -- a tighten-only notice -- and record it once."""
        if self.core_state == "CORE_ONLINE":
            self.core_state, self.core_since = "CORE_UNAVAILABLE", time.time()
            self.evidence.append("CORE_STATUS", correlation_id="CORE",
                                 detail={"state": "CORE_UNAVAILABLE", "since": self.core_since, "why": why})
        for edge in self.edges.values():
            try:
                edge.call("core_unavailable", {"since": self.core_since})
            except (WorkerUnavailable, WorkerProtocolError):
                pass
        return {"core": "CORE_UNAVAILABLE", "since": self.core_since}

    def push_policies(self):
        try:
            twin = self.core.twin()
            bundles = {n: self.core.policy_for(n) for n in self.edges
                       if twin["nodes"].get(n, {}).get("state") in ("CONNECTED", "ISOLATED", "REMOVED")
                       and twin["nodes"][n].get("edge_id")}
        except CoreUnavailable as e:
            return self._core_down(str(e))
        if self.core_state != "CORE_ONLINE":
            self.evidence.append("CORE_STATUS", correlation_id="CORE",
                                 detail={"state": "CORE_ONLINE", "reconnectedAfter": self.core_since})
            self.core_state, self.core_since = "CORE_ONLINE", None
        out = {}
        for node_id, bundle in bundles.items():
            try:
                out[node_id] = self.edges[node_id].call("install_policy", {"bundle": bundle})[0]
            except (WorkerUnavailable, WorkerProtocolError) as e:
                out[node_id] = {"decision": "UNAVAILABLE", "why": str(e)}
        return out

    def health(self):
        """Live states of the Core and every Edge, measured now and written to evidence for the Observatory."""
        try:
            core = {"state": self.core.status()["state"]}
        except CoreUnavailable:
            self._core_down("health check could not reach the Trust Core")
            core = {"state": "CORE_UNAVAILABLE", "since": self.core_since}
        edges = {}
        for node_id, edge in self.edges.items():
            try:
                st, _ = edge.call("status")
                edges[node_id] = {"state": "EDGE_ISOLATED" if st["nodeState"] == "ISOLATED" else "EDGE_ONLINE",
                                  "policyState": st["policyState"], "coreState": st["coreState"], "pid": st["pid"]}
            except (WorkerUnavailable, WorkerProtocolError):
                edges[node_id] = {"state": "EDGE_UNAVAILABLE"}
        snap = {"core": core, "edges": edges, "measuredAt": time.time()}
        self.evidence.append("MESH_HEALTH", correlation_id="MESH", detail=snap)
        return snap

    def detach(self, node_id):
        for d in (self.nodes, self.edges):
            w = d.pop(node_id, None)
            if w is not None:
                (w.worker if isinstance(w, _NodeWorker) else w).stop()

    def shutdown(self):
        for node_id in list(self.edges) + list(self.nodes):
            self.detach(node_id)

    # ------------------------------------------------------------------------------------------ transactions
    def _state(self, txid, state, **detail):
        self.evidence.txn(txid, state, **detail)

    def _result(self, txid, outcome, **kw):
        return dict({"transactionId": txid, "outcome": outcome,
                     "states": self.evidence.transaction(txid),
                     "evidenceRefs": [e["hash"] for e in self.evidence.events(txid)]}, **kw)

    def _on_edge_callback(self, dest_node):
        def handler(name, args):
            if name != "deliver" or args.get("node") != dest_node:
                raise PermissionError("an Edge may deliver only to the node it guards")
            nw = self.nodes[dest_node]
            if self._confirming == args["transactionId"]:
                # the Edge delivers a WRITE only after it has verified the Founder signature, so this is the
                # true position of that fact in the sequence
                self._state(args["transactionId"], "FOUNDER_CONFIRMATION_ENTERED", at="UMBRELLA-EDGE-" + dest_node)
            self._state(args["transactionId"], "REMOTE_EXECUTING", at=dest_node)
            nw._delivering = True
            try:
                response, rdigest = nw.call("handle", {"operation": args["operation"], "target": args["target"],
                                                       "payload": args["payload"]})
            finally:
                nw._delivering = False
            self._state(args["transactionId"], "DESTINATION_RESPONDED", at=dest_node, rawResponseDigest=rdigest)
            return {"response": response}
        return handler

    def originate(self, source_node, *, destination, operation, target, payload, capability, principal, workspace,
                  classification):
        txid, corr = "UBR-" + uuid.uuid4().hex, uuid.uuid4().hex
        if source_node not in self.nodes or source_node not in self.edges:
            self._state(txid, "RECEIVED", at="FABRIC", principal=principal, sourceNode=source_node,
                        destinationNode=destination, operation=operation, payloadDigest=digest(payload),
                        capabilityId=capability.get("capId"))
            self._state(txid, "UNAVAILABLE", at="FABRIC", why="SOURCE_UNAVAILABLE")
            return self._result(txid, "UNAVAILABLE", reasons=["SOURCE_UNAVAILABLE: %s" % source_node])
        try:
            status, _ = self.edges[source_node].call("status")     # the policy version the SOURCE EDGE holds;
            txn, _ = self.nodes[source_node].call("originate", {  # the Core is not asked on the data path
                "transactionId": txid, "correlationId": corr, "destination": destination, "operation": operation,
                "target": target, "payload": payload, "capability": capability, "principal": principal,
                "workspace": workspace, "classification": classification,
                "policyVersion": status["policyVersion"]})
        except (WorkerUnavailable, WorkerProtocolError) as e:
            self._state(txid, "UNAVAILABLE", at=source_node, why=str(e))
            return self._result(txid, "UNAVAILABLE", reasons=["SOURCE_UNAVAILABLE: %s" % e])
        return self.dispatch(source_node, txn)

    def dispatch(self, source_node, txn):
        """Carry an envelope produced by `source_node` through its own Edge and the destination Edge."""
        txid = txn.get("transactionId") if isinstance(txn, dict) else None
        txid = txid if isinstance(txid, str) and txid.startswith("UBR-") else "UBR-" + uuid.uuid4().hex
        if not self.core.alive():          # a local process check, not a Core call: a crashed Core is known at once
            self._core_down("the Trust Core process is not running")
        v = validate(txn)
        if v:
            self._state(txid, "REJECTED", at="FABRIC", why=v)
            return self._result(txid, "REJECTED", reasons=v)
        # every presentation of an envelope is recorded with the identities it CLAIMS, before any Edge rules on them
        self._state(txid, "RECEIVED", at="FABRIC", principal=txn["principal"], sourceNode=txn["sourceNode"],
                    presentedBy=source_node, destinationNode=txn["destinationNode"], operation=txn["operation"],
                    payloadDigest=txn["payloadDigest"], capabilityId=txn["capability"].get("capId"))
        src_edge = self.edges.get(source_node)
        try:
            out, _ = src_edge.call("outbound", {"txn": txn})
        except (AttributeError, WorkerUnavailable, WorkerProtocolError) as e:
            self._state(txid, "UNAVAILABLE", at="SOURCE_EDGE", why=str(e))
            return self._result(txid, "UNAVAILABLE", reasons=["SOURCE_EDGE_UNAVAILABLE"])
        if out["decision"] != "SOURCE_EDGE_AUTHORIZED":
            self._state(txid, "REFUSED", at=out["edgeId"], why=out["reasons"])
            return self._result(txid, "REFUSED", refusedAt=out["edgeId"], reasons=out["reasons"])
        signed = out["transaction"]
        if out.get("degraded"):
            self._state(txid, "SOURCE_EDGE_DEGRADED_READ", at=out["edgeId"], policyVersion=signed["policyVersion"],
                        degraded=out["degraded"])
        else:
            self._state(txid, "SOURCE_EDGE_AUTHORIZED", at=out["edgeId"], policyVersion=signed["policyVersion"])
        dest = signed["destinationNode"]
        dest_edge = self.edges.get(dest)
        if dest_edge is None or dest not in self.nodes:
            self._state(txid, "UNAVAILABLE", at="FABRIC", why="DESTINATION_EDGE_UNAVAILABLE")
            return self._result(txid, "UNAVAILABLE", reasons=["DESTINATION_EDGE_UNAVAILABLE: %s" % dest])
        self._state(txid, "DISPATCHED", at="FABRIC", destinationEdge="UMBRELLA-EDGE-" + dest)
        try:
            r, _ = dest_edge.call("inbound", {"txn": signed}, on_callback=self._on_edge_callback(dest))
        except (WorkerUnavailable, WorkerProtocolError) as e:
            self._state(txid, "UNAVAILABLE", at="DESTINATION_EDGE", why=str(e))
            return self._result(txid, "UNAVAILABLE", reasons=["DESTINATION_UNAVAILABLE: %s" % e])
        return self._finish(txid, signed, r)

    def _finish(self, txid, signed, r):
        prov = {"sourceNode": signed["sourceNode"], "sourceEdge": signed["sourceEdge"],
                "destinationNode": signed["destinationNode"], "destinationEdge": r["edgeId"],
                "principal": signed["principal"], "capabilityId": signed["capability"]["capId"],
                "routeId": signed["capability"]["routeId"], "policyVersion": signed["policyVersion"],
                "poweredBy": POWERED_BY, "coreOnDataPath": False}
        if r["decision"] == "FOUNDER_CONFIRMATION_REQUIRED":
            self._pending[r["challenge"]["challengeId"]] = (signed, r["edgeId"])
            self._state(txid, "FOUNDER_CONFIRMATION_REQUIRED", at=r["edgeId"],
                        challengeId=r["challenge"]["challengeId"])
            return self._result(txid, "FOUNDER_CONFIRMATION_REQUIRED", challenge=r["challenge"], provenance=prov)
        if r["decision"] != "DELIVERED":
            self._state(txid, "REFUSED", at=r["edgeId"], why=r["reasons"])
            return self._result(txid, "REFUSED", refusedAt=r["edgeId"], reasons=r["reasons"], provenance=prov)
        if r.get("degraded"):
            self._state(txid, "DEGRADED_READ", at=r["edgeId"], degraded=r["degraded"])
        self._state(txid, "RESPONSE_VALIDATED", at=r["edgeId"], responseDigest=r["responseDigest"],
                    withheldFields=r["withheldFields"])
        outcome = "COMPLETE_DEGRADED" if r.get("degraded") else "COMPLETE"
        self._state(txid, outcome, at="FABRIC")
        return self._result(txid, outcome, response=r["response"], responseDigest=r["responseDigest"],
                            withheldFields=r["withheldFields"], provenance=prov, degraded=r.get("degraded"),
                            confirmationStatus=r.get("confirmationStatus"))

    def confirm(self, confirmation):
        item = self._pending.get(confirmation.get("challengeId"))
        if item is None:
            return {"outcome": "REFUSED", "reasons": ["no pending protected transaction for that challenge"]}
        signed, edge_id = item
        dest = signed["destinationNode"]
        self._confirming = signed["transactionId"]
        try:
            r, _ = self.edges[dest].call("confirm", {"challengeId": confirmation["challengeId"],
                                                     "signer": confirmation.get("signer"),
                                                     "signature": confirmation.get("signature"),
                                                     "payload": signed["payload"]},
                                         on_callback=self._on_edge_callback(dest))
        except (KeyError, WorkerUnavailable, WorkerProtocolError) as e:
            self._state(signed["transactionId"], "UNAVAILABLE", at=edge_id, why=str(e))
            return self._result(signed["transactionId"], "UNAVAILABLE", reasons=[str(e)])
        finally:
            self._confirming = None
        if r["decision"] == "DELIVERED":
            self._pending.pop(confirmation["challengeId"], None)
        return self._finish(signed["transactionId"], signed, r)
