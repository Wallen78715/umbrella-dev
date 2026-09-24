"""UMBRELLA TRUST CORE -- the control plane.

    THE CORE GOVERNS. IT NEVER CARRIES A PAYLOAD.

It owns the Trust Graph and signs two kinds of material with its own Ed25519 key (established primitive, the
`cryptography` package already in use):
  * POLICY BUNDLES, one per Edge: the routes touching that Edge's node, peer Edge public keys, node states and a
    monotonically increasing policy version, with an expiry.
  * ROUTE CAPABILITIES: principal, route, source node, destination node, operations, workspace, scope, expiry,
    maximum uses, policy version.
What a Core signature proves: this Core issued this exact material. It does not prove the requester is honest.

Every change to the graph is a two-step Founder-confirmed change (propose -> challenge -> signed commit). The Core
cannot confirm on the Founder's behalf: it holds only the Founder's public key.
"""
import copy
import json
import os
import secrets
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .. import founder as F
from ..canonical import canonical, digest
from . import MESH_PROTOCOL_VERSION, POLICY_SCHEMA, POWERED_BY
from .evidence import MeshEvidence
from .graph import TrustGraph, GraphError

CHANGE_KINDS = ("REGISTER_NODE", "CONNECT_NODE", "ADD_ROUTE", "REVOKE_ROUTE", "ISOLATE_NODE", "RESTORE_NODE",
                "REMOVE_NODE", "GRANT_CAPABILITY", "REBIND_EDGE")


class CoreRefused(RuntimeError):
    pass


class TrustCore:
    def __init__(self, state_dir, founder_public_key, *, policy_ttl=600.0, change_ttl=120.0, pins=None):
        os.makedirs(state_dir, exist_ok=True)
        self.dir, self.founder_pub = state_dir, founder_public_key
        self.policy_ttl, self.change_ttl = policy_ttl, change_ttl
        self.pins = pins or {}                               # real-product identity pins, e.g. {"MIND": {...}}
        self.evidence = MeshEvidence(os.path.join(state_dir, "mesh-evidence.jsonl"))
        key_path = os.path.join(state_dir, "core.key")
        if not os.path.exists(key_path):
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(Ed25519PrivateKey.generate().private_bytes(
                    serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex())
        with open(key_path) as f:
            self._sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read().strip()))
        self.public_key = self._sk.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw).hex()
        self._graph_path = os.path.join(state_dir, "trust-graph.json")
        if os.path.exists(self._graph_path):
            with open(self._graph_path) as f:
                saved = json.load(f)
            self.graph, self.policy_version = TrustGraph(saved["graph"]), saved["policyVersion"]
        else:
            self.graph, self.policy_version = TrustGraph(), 1
            self.graph.register("FOUNDER_CHANNEL", "PRINCIPAL_CHANNEL")
            for pid in ("MIND", "CYBERKIDZ", "HEALTHKIDZ", "LION_LAND", "CAPTAIN_COMMANDER", "HOLLYWOOD_ZERO", "HQ"):
                self.graph.register(pid, "REAL_PRODUCT")       # KNOWN products: NOT_CONNECTED until real artefacts
            self._save()
        self._pending = {}
        self._consumed = self._load_consumed()

    # ------------------------------------------------------------------------------------------ persistence
    def _save(self):
        tmp = self._graph_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"graph": self.graph.data, "policyVersion": self.policy_version}, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._graph_path)

    def _load_consumed(self):
        p = os.path.join(self.dir, "consumed-change-nonces.jsonl")
        if not os.path.exists(p):
            return set()
        with open(p) as f:
            return {json.loads(ln)["nonce"] for ln in f if ln.strip()}

    def _consume(self, nonce):
        with open(os.path.join(self.dir, "consumed-change-nonces.jsonl"), "a") as f:
            f.write(json.dumps({"nonce": nonce}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._consumed.add(nonce)

    def sign(self, obj):
        return self._sk.sign(canonical(obj)).hex()

    # ------------------------------------------------------------------------------------------ Founder-gated change
    def propose(self, change):
        if change.get("kind") not in CHANGE_KINDS:
            raise CoreRefused("undeclared change kind %r" % change.get("kind"))
        now = time.time()
        c = {"kind": "CORE_CHANGE", "challengeId": secrets.token_hex(16), "nonce": secrets.token_hex(16),
             "change": copy.deepcopy(change), "changeDigest": digest(change), "issuedAt": now,
             "expiresAt": now + self.change_ttl, "protocol": MESH_PROTOCOL_VERSION}
        self._pending[c["challengeId"]] = c
        self.evidence.append("CORE_CHANGE_PROPOSED", correlation_id=c["challengeId"],
                             detail={"changeKind": change["kind"], "changeDigest": c["changeDigest"]})
        return c

    def commit(self, confirmation):
        c = self._pending.get(confirmation.get("challengeId"))
        why = []
        if c is None:
            why.append("no such change was proposed by this Core")
        elif c["nonce"] in self._consumed:
            why.append("REPLAY: this change confirmation was already used")
        elif confirmation.get("signer") != F.key_id(self.founder_pub) or \
                not F.verify_signature(self.founder_pub, c, confirmation.get("signature", "")):
            why.append("the Founder signature does not verify over the change this Core proposed")
        if not why:
            self._consume(c["nonce"])
            if time.time() > c["expiresAt"]:
                why.append("EXPIRED: the change confirmation arrived after its challenge expired")
        if why:
            self.evidence.append("CORE_CHANGE_REFUSED", correlation_id=confirmation.get("challengeId"),
                                 detail={"why": why})
            raise CoreRefused("; ".join(why))
        try:
            result = self._apply(c["change"])
        except GraphError as e:
            self.evidence.append("CORE_CHANGE_REFUSED", correlation_id=c["challengeId"], detail={"why": [str(e)]})
            raise CoreRefused(str(e))
        self.evidence.append("CORE_CHANGE_COMMITTED", correlation_id=c["challengeId"],
                             detail={"changeKind": c["change"]["kind"], "changeDigest": c["changeDigest"],
                                     "policyVersion": self.policy_version,
                                     "confirmationStatus": F.CONFIRMATION_STATUS})
        return result

    def _apply(self, ch):
        k, g = ch["kind"], self.graph
        if k == "GRANT_CAPABILITY":
            return self._grant(ch)
        if k == "REGISTER_NODE":
            g.register(ch["node_id"], ch["node_type"])
        elif k == "CONNECT_NODE":
            node = g.node(ch["node_id"])
            verified = False
            if node["node_type"] == "REAL_PRODUCT":
                pin = self.pins.get(ch["node_id"])
                if pin is None:
                    raise GraphError("%s has no frozen artefact pin; it stays NOT_CONNECTED" % ch["node_id"])
                if {k2: ch["identity"].get(k2) for k2 in ("commit", "tree")} != \
                        {k2: pin[k2] for k2 in ("commit", "tree")}:
                    raise GraphError("%s identity does not match its pinned frozen candidate" % ch["node_id"])
                verified = True
            elif ch["identity"].get("node_type") != "SYNTHETIC_TEST_NODE" or \
                    ch["identity"].get("node_id") != ch["node_id"]:
                raise GraphError("the node's own handshake does not match %s as a SYNTHETIC_TEST_NODE"
                                 % ch["node_id"])
            g.connect(ch["node_id"], ch["edge_id"], ch.get("edge_key"), ch["identity"], verified)
        elif k == "REBIND_EDGE":
            g.rebind(ch["node_id"], ch["edge_key"], ch["identity"])
        elif k == "ADD_ROUTE":
            g.add_route(ch["route_id"], ch["source"], ch["destination"], ch["operations"])
        elif k == "REVOKE_ROUTE":
            g.revoke_route(ch["route_id"])
        elif k == "ISOLATE_NODE":
            g.set_state(ch["node_id"], "ISOLATED")
        elif k == "RESTORE_NODE":
            g.set_state(ch["node_id"], "CONNECTED")
        elif k == "REMOVE_NODE":
            g.set_state(ch["node_id"], "REMOVED")
        self.policy_version += 1
        self._save()
        return {"policyVersion": self.policy_version}

    # ------------------------------------------------------------------------------------------ signed material
    def _grant(self, ch):
        r = self.graph.data["routes"].get(ch["route_id"])
        if r is None or r["state"] != "ACTIVE":
            raise GraphError("capabilities are granted only on ACTIVE routes")
        if not set(ch["operations"]) <= set(r["operations"]):
            raise GraphError("capability operations exceed the route")
        now = time.time()
        cap = {"schema": POLICY_SCHEMA, "capId": "cap-" + secrets.token_hex(12), "principal": ch["principal"],
               "routeId": r["route_id"], "source": r["source"], "destination": r["destination"],
               "operations": sorted(ch["operations"]), "workspace": ch["workspace"],
               "issuedAt": now, "expiresAt": now + float(ch.get("ttl", 300)), "maxUses": int(ch.get("maxUses", 1)),
               "policyVersion": self.policy_version}
        cap["coreSignature"] = self.sign(cap)
        self.evidence.append("CAPABILITY_ISSUED", correlation_id=cap["capId"], principal=ch["principal"],
                             detail={"routeId": r["route_id"], "operations": cap["operations"],
                                     "expiresAt": cap["expiresAt"], "maxUses": cap["maxUses"]})
        return cap

    def policy_for(self, node_id):
        n = self.graph.node(node_id)
        routes = [copy.deepcopy(r) for r in self.graph.data["routes"].values() if node_id in (r["source"], r["destination"])]
        peers = {p for r in routes for p in (r["source"], r["destination"])} | {node_id}
        now = time.time()
        b = {"schema": POLICY_SCHEMA, "edgeId": n["edge_id"], "nodeId": node_id, "policyVersion": self.policy_version,
             "issuedAt": now, "expiresAt": now + self.policy_ttl, "corePublicKey": self.public_key,
             "nodes": {p: {"state": self.graph.node(p)["state"], "edgeKey": self.graph.node(p)["edge_key"],
                           "edgeId": self.graph.node(p)["edge_id"]}
                       for p in sorted(peers)},
             "routes": routes, "poweredBy": POWERED_BY}
        b["coreSignature"] = self.sign(b)
        self.evidence.append("POLICY_ISSUED", correlation_id=n["edge_id"],
                             detail={"nodeId": node_id, "policyVersion": self.policy_version})
        return b

    def route_permits(self, source, destination, operation):
        return self.graph.route_permits(source, destination, operation)

    # ------------------------------------------------------------------------------------------ digital twin
    def twin(self):
        """DESCRIPTIVE ONLY. A deep copy: nothing done to it reaches the Core, and it carries no authority."""
        v = self.graph.view()
        for n in v["nodes"].values():
            n["presence"] = ("VERIFIED_NODE" if n["verified"] and n["state"] == "CONNECTED" else
                             "CONNECTED_NODE" if n["state"] == "CONNECTED" else
                             "KNOWN_PRODUCT" if n["node_type"] == "REAL_PRODUCT" else n["state"])
            n.pop("edge_key", None)
        v.update(policyVersion=self.policy_version, authority="NONE -- this twin describes; it grants nothing",
                 poweredBy=POWERED_BY)
        return v
