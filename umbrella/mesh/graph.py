"""TRUST GRAPH -- the machine truth every route, policy and future visual is derived from.

Pure data and rules; no I/O. Only the Trust Core mutates it, and only through Founder-confirmed changes.
"""
import copy
import re

REAL_PRODUCTS = ("MIND", "CYBERKIDZ", "HEALTHKIDZ", "LION_LAND", "CAPTAIN_COMMANDER", "HOLLYWOOD_ZERO", "HQ")
RESERVED = REAL_PRODUCTS + ("WHITEBOXX", "UMBRELLA", "FOUNDER_CHANNEL", "TRUST_CORE")
NODE_TYPES = ("REAL_PRODUCT", "SYNTHETIC_TEST_NODE", "PRINCIPAL_CHANNEL")
NODE_STATES = ("NOT_CONNECTED", "DISCOVERED_UNTRUSTED", "CONNECTED", "ISOLATED", "REMOVED")
CLASSIFICATIONS = ("PUBLIC", "INTERNAL", "PROTECTED", "SENSITIVE", "FOUNDER_CONTROLLED", "CHILD_RELATED",
                   "SECURITY_MATERIAL")
OP_KINDS = ("READ", "WRITE")                       # every WRITE requires Founder confirmation at the destination Edge
SYNTHETIC_ID = re.compile(r"^TEST-NODE-[A-Z0-9]{1,16}$")
# DEGRADED READS (Founder directive, Phase 6): opt-in per route operation, READ only, PUBLIC or INTERNAL only.
# Cap: 60 s. It bounds the revocation race -- an Edge cut off from the Core may act on a revocation it cannot see for
# at most one minute, and only for low-risk reads -- while covering a Core restart. Writes never degrade.
MAX_DEGRADED_READ_SECONDS = 60
DEGRADABLE_CLASSIFICATIONS = ("PUBLIC", "INTERNAL")


class GraphError(ValueError):
    pass


class TrustGraph:
    def __init__(self, data=None):
        self.data = data or {"nodes": {}, "routes": {}}

    # -------------------------------------------------------------------------------------------- nodes
    def register(self, node_id, node_type):
        if node_type not in NODE_TYPES:
            raise GraphError("node type %r is not declared" % node_type)
        if node_id in self.data["nodes"]:
            raise GraphError("node %s already exists" % node_id)
        if node_type == "SYNTHETIC_TEST_NODE":
            if node_id in RESERVED or not SYNTHETIC_ID.match(node_id):
                raise GraphError("a synthetic node must be named TEST-NODE-*, never a real product (%s)" % node_id)
        elif node_type == "REAL_PRODUCT" and node_id not in REAL_PRODUCTS:
            raise GraphError("%s is not a known real product" % node_id)
        state = "CONNECTED" if node_type == "PRINCIPAL_CHANNEL" else (
            "NOT_CONNECTED" if node_type == "REAL_PRODUCT" else "DISCOVERED_UNTRUSTED")
        self.data["nodes"][node_id] = {"node_id": node_id, "node_type": node_type, "state": state,
                                       "edge_id": None, "edge_key": None, "identity": None, "verified": False}

    def node(self, node_id):
        n = self.data["nodes"].get(node_id)
        if n is None:
            raise GraphError("unknown node %s" % node_id)
        return n

    def connect(self, node_id, edge_id, edge_key, identity, verified):
        n = self.node(node_id)
        if n["state"] not in ("NOT_CONNECTED", "DISCOVERED_UNTRUSTED"):
            raise GraphError("%s is %s and cannot be connected" % (node_id, n["state"]))
        n.update(state="CONNECTED", edge_id=edge_id, edge_key=edge_key, identity=identity, verified=bool(verified))

    def rebind(self, node_id, edge_key, identity):
        """A restarted Edge's new key. Only for a node already bound, and only if the node is still the same node."""
        n = self.node(node_id)
        if n["state"] not in ("CONNECTED", "ISOLATED") or not n["edge_id"]:
            raise GraphError("%s is %s; only a bound node's Edge can be re-bound" % (node_id, n["state"]))
        if identity != n["identity"]:
            raise GraphError("%s's handshake changed; a re-bind is not a new connection" % node_id)
        n["edge_key"] = edge_key

    def set_state(self, node_id, state):
        n = self.node(node_id)
        allowed = {"ISOLATED": ("CONNECTED",), "CONNECTED": ("ISOLATED",), "REMOVED": NODE_STATES}
        if state not in allowed or n["state"] not in allowed[state] or n["state"] == "REMOVED":
            raise GraphError("%s cannot go from %s to %s" % (node_id, n["state"], state))
        n["state"] = state
        if state == "REMOVED":
            for r in self.data["routes"].values():
                if node_id in (r["source"], r["destination"]):
                    r["state"] = "REVOKED"

    # -------------------------------------------------------------------------------------------- routes
    def add_route(self, route_id, source, destination, operations):
        if route_id in self.data["routes"]:
            raise GraphError("route %s already exists" % route_id)
        if source == destination:
            raise GraphError("a route joins two different nodes")
        for end in (source, destination):
            if self.node(end)["state"] != "CONNECTED":
                raise GraphError("route endpoint %s is %s; routes exist only between CONNECTED nodes"
                                 % (end, self.node(end)["state"]))
        for op, spec in operations.items():
            if spec.get("kind") not in OP_KINDS or spec.get("classification") not in CLASSIFICATIONS:
                raise GraphError("operation %s needs a kind in %s and a classification" % (op, OP_KINDS))
            if not isinstance(spec.get("response_fields"), list):
                raise GraphError("operation %s must declare the response fields it may release" % op)
            grace = spec.get("degraded_read_seconds", 0)
            if grace:
                if spec["kind"] != "READ" or spec["classification"] not in DEGRADABLE_CLASSIFICATIONS:
                    raise GraphError("degraded reads are only for low-risk READ operations (PUBLIC or INTERNAL): %s" % op)
                if isinstance(grace, bool) or not isinstance(grace, (int, float)) or \
                        not 0 < grace <= MAX_DEGRADED_READ_SECONDS:
                    raise GraphError("degraded_read_seconds must be in (0, %s]: %s" % (MAX_DEGRADED_READ_SECONDS, op))
        self.data["routes"][route_id] = {"route_id": route_id, "source": source, "destination": destination,
                                         "operations": copy.deepcopy(operations), "state": "ACTIVE"}

    def revoke_route(self, route_id):
        r = self.data["routes"].get(route_id)
        if r is None:
            raise GraphError("unknown route %s" % route_id)
        r["state"] = "REVOKED"

    def route_permits(self, source, destination, operation):
        """Every reason this crossing is not permitted by the graph. Empty list means the graph permits it."""
        why = []
        for end in (source, destination):
            n = self.data["nodes"].get(end)
            if n is None:
                return ["UNKNOWN_NODE: %s" % end]
            if n["state"] != "CONNECTED":
                why.append("NODE_%s: %s" % (n["state"], end))
        live = [r for r in self.data["routes"].values() if r["source"] == source and r["destination"] == destination]
        if not live:
            why.append("ROUTE_NOT_FOUND: %s -> %s" % (source, destination))
        elif not any(r["state"] == "ACTIVE" for r in live):
            why.append("ROUTE_REVOKED: %s -> %s" % (source, destination))
        elif not any(r["state"] == "ACTIVE" and operation in r["operations"] for r in live):
            why.append("OPERATION_NOT_ON_ROUTE: %s" % operation)
        return why

    def view(self):
        return copy.deepcopy(self.data)
