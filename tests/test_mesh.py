"""TRUST MESH battery. Real MIND (the first real node) plus SYNTHETIC_TEST_NODEs proving generic mesh mechanics.
Synthetic proof ceiling: nothing here shows that any real product other than MIND is connected."""
import ast
import copy
import json
import os
import shutil
import tempfile
import time
import unittest

from harness import MIND_ROOT, WBX_ROOT, F, P
from umbrella import manifests as M
from umbrella.ledger import Ledger, LedgerCorrupt
from umbrella.mesh import FORBIDDEN_NAMES, POWERED_BY
from umbrella.mesh.core import TrustCore, CoreRefused
from umbrella.mesh.evidence import MESH_EVENTS
from umbrella.orchestrator import Umbrella
from umbrella import session_capability as SC

OPS = {"read_summary": {"kind": "READ", "classification": "INTERNAL", "response_fields": ["movement_minutes"]},
       "write_note": {"kind": "WRITE", "classification": "PROTECTED", "response_fields": ["recorded", "noteDigest"]}}
MIND_OPS = {cid: {"kind": "WRITE" if cap["kind"] == "PROTECTED_WRITE" else "READ",
                  "classification": "PROTECTED" if cap["kind"] == "PROTECTED_WRITE" else "INTERNAL",
                  "response_fields": []} for cid, cap in M.MIND_MANIFEST["capabilities"].items()}
HAPPY = ["RECEIVED", "SOURCE_EDGE_AUTHORIZED", "DISPATCHED", "REMOTE_EXECUTING", "DESTINATION_RESPONDED",
         "RESPONSE_VALIDATED", "COMPLETE"]


class Mesh:
    """Trust Core + Fabric + the Phase 1A UMBRELLA (MIND and WHITEBOXX) attached to the Core, plus synthetic nodes."""

    def __init__(self, nodes=("TEST-NODE-A", "TEST-NODE-B", "TEST-NODE-C"), modes=None, with_mind=True,
                 change_ttl=120.0, edge_challenge_ttl=120.0):
        from umbrella.mesh.fabric import Fabric
        self.dir = tempfile.mkdtemp(prefix="umbrella-mesh-")
        self.fk, self.gk = os.path.join(self.dir, "founder.key"), os.path.join(self.dir, "guest.key")
        self.fpub, self.gpub = F.generate_keypair(self.fk), F.generate_keypair(self.gk)
        self.core = TrustCore(os.path.join(self.dir, "core"), self.fpub, change_ttl=change_ttl,
                              pins={"MIND": M.MIND_MANIFEST["candidateIdentity"]})
        self.fabric = Fabric(self.core, os.path.join(self.dir, "fabric"), wbx_root=WBX_ROOT,
                             founder_public_key=self.fpub, edge_challenge_ttl=edge_challenge_ttl)
        self.u = None
        if with_mind:
            self.u = Umbrella(os.path.join(self.dir, "umbrella"), mind_root=MIND_ROOT, wbx_root=WBX_ROOT,
                              principals={"founder": {"publicKey": self.fpub, "role": "founder"}}, mesh=self.core)
            self.u.connect("WHITEBOXX")
            self.u.connect("MIND")
            self.do({"kind": "CONNECT_NODE", "node_id": "MIND", "edge_id": "UMBRELLA-EDGE-MIND", "edge_key": None,
                     "identity": self.u.systems["MIND"].identity})
            self.do({"kind": "ADD_ROUTE", "route_id": "R-FOUNDER-MIND", "source": "FOUNDER_CHANNEL",
                     "destination": "MIND", "operations": MIND_OPS})
            self.caps = {}
            self.session = self._mind_session()
        for n in nodes:
            self.add_node(n, (modes or {}).get(n, "honest"))

    # --- Founder-confirmed Core change
    def do(self, change, key=None):
        c = self.core.propose(change)
        r = self.core.commit(F.sign_challenge(key or self.fk, c))
        self.fabric.push_policies()
        return r

    def add_node(self, node_id, mode="honest"):
        self.do({"kind": "REGISTER_NODE", "node_id": node_id, "node_type": "SYNTHETIC_TEST_NODE"})
        self.do(self.fabric.attach_synthetic(node_id, mode))

    def route(self, rid, src, dst, ops=None):
        self.do({"kind": "ADD_ROUTE", "route_id": rid, "source": src, "destination": dst, "operations": ops or OPS})

    def grant(self, rid, ops=("read_summary", "write_note"), principal="op", workspace="w1", ttl=300, uses=10):
        return self.do({"kind": "GRANT_CAPABILITY", "route_id": rid, "operations": list(ops), "principal": principal,
                        "workspace": workspace, "ttl": ttl, "maxUses": uses})

    def send(self, src, dst, cap, op="read_summary", payload=None, principal="op", workspace="w1", cls=None):
        return self.fabric.originate(src, destination=dst, operation=op, target="t", payload=payload or {},
                                     capability=cap, principal=principal, workspace=workspace,
                                     classification=cls or OPS[op]["classification"])

    # --- MIND arm (Phase 1A chain, unchanged)
    def _mind_session(self):
        r = self.u.handle(P.make("SESSION_OPEN_REQUEST", "founder", {"workspace": "w1", "scope": ["mind.ask"]}))
        c = F.sign_challenge(self.fk, r["challenge"])
        r2 = self.u.handle(P.make("SESSION_OPEN_CONFIRM", "founder", c, source="FOUNDER_CHANNEL"))
        self.caps[r2["session"]] = r2["sessionCapability"]
        return r2["session"]

    def ask_mind(self, q="briefing"):
        env = P.make("REASONING_REQUEST", "founder", {"workspace": "w1", "question": q}, session=self.session,
                     capability="mind.ask")
        return self.u.handle(SC.attach(env, self.caps[self.session]))

    def destroy(self):
        self.fabric.shutdown()
        if self.u:
            self.u.shutdown()
        shutil.rmtree(self.dir, ignore_errors=True)


class Octopus(unittest.TestCase):
    """Shared mesh for read-mostly proofs. Routes: A->B, A->C, B->C; MIND arm from the Founder channel."""

    @classmethod
    def setUpClass(cls):
        cls.m = Mesh()
        cls.m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cls.m.route("R-A-C", "TEST-NODE-A", "TEST-NODE-C")
        cls.m.route("R-B-C", "TEST-NODE-B", "TEST-NODE-C")
        cls.cap_ab = cls.m.grant("R-A-B")

    @classmethod
    def tearDownClass(cls):
        cls.m.destroy()

    def test_m01_edge_to_edge_read_with_minimum_disclosure(self):
        r = self.m.send("TEST-NODE-A", "TEST-NODE-B", self.cap_ab)
        self.assertEqual(r["outcome"], "COMPLETE", r.get("reasons"))
        self.assertEqual(r["response"], {"movement_minutes": 20})
        self.assertEqual(r["withheldFields"], ["internal_notes", "raw_history"])
        self.assertEqual(r["states"], HAPPY)
        self.assertEqual(r["states"], self.m.core.evidence.transaction(r["transactionId"]))
        pv = r["provenance"]
        self.assertEqual((pv["sourceEdge"], pv["destinationEdge"]),
                         ("UMBRELLA-EDGE-TEST-NODE-A", "UMBRELLA-EDGE-TEST-NODE-B"))
        self.assertEqual(pv["poweredBy"], POWERED_BY)
        self.assertFalse(pv["coreOnDataPath"])

    def test_m05_cross_node_capability_reuse_wrong_destination_route_hopping(self):
        r = self.m.send("TEST-NODE-A", "TEST-NODE-C", self.cap_ab)          # route A->C exists; capability is A->B
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("CAPABILITY_MISMATCH: destination", r.get("reasons", []))
        r = self.m.send("TEST-NODE-B", "TEST-NODE-C", self.cap_ab)          # B forwards A's capability onwards
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("CAPABILITY_MISMATCH: source", r.get("reasons", []))
        r = self.m.send("TEST-NODE-A", "TEST-NODE-B", self.cap_ab, principal="someone-else")
        self.assertIn("CAPABILITY_MISMATCH: principal", r.get("reasons", []))
        r = self.m.send("TEST-NODE-A", "TEST-NODE-B", self.cap_ab, workspace="w2")
        self.assertIn("CAPABILITY_MISMATCH: workspace", r.get("reasons", []))

    def test_m12_core_bypass_foreign_signatures_and_policy_schema(self):
        other = TrustCore(os.path.join(self.m.dir, "rogue-core"), self.m.fpub)
        edge = self.m.fabric.edges["TEST-NODE-B"]
        rogue = other.policy_for("FOUNDER_CHANNEL")
        rogue.update(edgeId="UMBRELLA-EDGE-TEST-NODE-B", nodeId="TEST-NODE-B", corePublicKey=other.public_key)
        rogue["coreSignature"] = other.sign({k: v for k, v in rogue.items() if k != "coreSignature"})
        r, _ = edge.call("install_policy", {"bundle": rogue})
        self.assertIn("POLICY_SIGNATURE_INVALID: not signed by the pinned Trust Core", r.get("reasons", []))
        b = self.m.core.policy_for("TEST-NODE-B")
        b["schema"] = "2"
        b["coreSignature"] = self.m.core.sign({k: v for k, v in b.items() if k != "coreSignature"})
        r, _ = edge.call("install_policy", {"bundle": b})
        self.assertIn("POLICY_SCHEMA_UNSUPPORTED: '2'", r.get("reasons", []))
        r, _ = edge.call("install_policy", {"bundle": self.m.core.policy_for("TEST-NODE-A")})
        self.assertIn("POLICY_FOR_ANOTHER_EDGE", r.get("reasons", []))
        forged = dict(self.cap_ab, expiresAt=time.time() + 10 ** 6)          # tampered after the Core signed it
        r = self.m.send("TEST-NODE-A", "TEST-NODE-B", forged)
        self.assertIn("CAPABILITY_SIGNATURE_INVALID: not issued by the pinned Trust Core", r.get("reasons", []))

    def test_m13_edge_bypass_is_unavailable(self):
        with self.assertRaises(PermissionError):
            self.m.fabric.nodes["TEST-NODE-B"].call("handle", {"operation": "read_summary", "target": "t",
                                                               "payload": {}})
        with self.assertRaises(PermissionError):
            self.m.fabric._on_edge_callback("TEST-NODE-B")("deliver", {"node": "TEST-NODE-C", "transactionId": "x",
                                                                        "operation": "read_summary", "target": "t",
                                                                        "payload": {}})
        pkg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "umbrella")
        sites = set()
        for d, _, files in os.walk(pkg):
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(d, f)) as fh:
                        tree = ast.parse(fh.read())
                    stack = []

                    def visit(node):
                        named = isinstance(node, ast.FunctionDef)
                        if named:
                            stack.append(node.name)
                        if (isinstance(node, ast.Assign) and any(
                                isinstance(t, ast.Attribute) and t.attr == "_delivering" for t in node.targets)
                                and isinstance(node.value, ast.Constant) and node.value.value is True):
                            sites.add("%s:%s" % (f, stack[-1]))           # innermost function only
                        for child in ast.iter_child_nodes(node):
                            visit(child)
                        if named:
                            stack.pop()
                    visit(tree)
        self.assertEqual(sites, {"fabric.py:handler"})

    def test_m14_tampered_signed_transaction_and_destination_mismatch(self):
        node = self.m.fabric.nodes["TEST-NODE-A"]
        txn, _ = node.call("originate", {"transactionId": "UBR-" + "1" * 32, "correlationId": "c",
                                         "destination": "TEST-NODE-B", "operation": "read_summary", "target": "t",
                                         "payload": {}, "capability": self.cap_ab, "principal": "op",
                                         "workspace": "w1", "classification": "INTERNAL",
                                         "policyVersion": self.m.core.policy_version})
        signed, _ = self.m.fabric.edges["TEST-NODE-A"].call("outbound", {"txn": txn})
        signed = signed["transaction"]
        tampered = dict(signed, target="another-target")                     # changed after the source Edge signed
        r, _ = self.m.fabric.edges["TEST-NODE-B"].call("inbound", {"txn": tampered})
        self.assertIn("SOURCE_EDGE_SIGNATURE_INVALID: not signed by the source node's bound Edge", r.get("reasons", []))
        r, _ = self.m.fabric.edges["TEST-NODE-C"].call("inbound", {"txn": signed})   # delivered to the wrong Edge
        self.assertIn("DESTINATION_MISMATCH: this Edge guards TEST-NODE-C", r.get("reasons", []))

    def test_m20_twin_is_descriptive_and_presence_is_exact(self):
        t = self.m.core.twin()
        pres = {k: v["presence"] for k, v in t["nodes"].items()}
        self.assertEqual(pres["MIND"], "VERIFIED_NODE")
        self.assertEqual(pres["TEST-NODE-A"], "CONNECTED_NODE")
        for real in ("CYBERKIDZ", "HEALTHKIDZ", "LION_LAND", "CAPTAIN_COMMANDER", "HOLLYWOOD_ZERO", "HQ"):
            self.assertEqual(pres[real], "KNOWN_PRODUCT")
            self.assertEqual(t["nodes"][real]["state"], "NOT_CONNECTED")
        self.assertTrue(all(n["node_type"] == "SYNTHETIC_TEST_NODE" for k, n in t["nodes"].items()
                            if k.startswith("TEST-NODE-")))
        t["nodes"]["TEST-NODE-A"]["state"] = "ISOLATED"
        t["routes"]["R-A-B"]["state"] = "REVOKED"
        self.assertEqual(self.m.core.graph.node("TEST-NODE-A")["state"], "CONNECTED")
        self.assertEqual(self.m.send("TEST-NODE-A", "TEST-NODE-B", self.cap_ab)["outcome"], "COMPLETE")
        blob = json.dumps([self.m.core.twin(), self.m.core.policy_for("TEST-NODE-A")])
        for name in FORBIDDEN_NAMES:
            self.assertNotIn(name, blob)

    def test_m21_envelope_version_and_undeclared_fields_rejected(self):
        node = self.m.fabric.nodes["TEST-NODE-A"]
        txn, _ = node.call("originate", {"transactionId": "UBR-" + "2" * 32, "correlationId": "c",
                                         "destination": "TEST-NODE-B", "operation": "read_summary", "target": "t",
                                         "payload": {}, "capability": self.cap_ab, "principal": "op",
                                         "workspace": "w1", "classification": "INTERNAL",
                                         "policyVersion": self.m.core.policy_version})
        self.assertEqual(self.m.fabric.dispatch("TEST-NODE-A", dict(txn, meshProtocol="0.9.0"))["outcome"], "REJECTED")
        self.assertEqual(self.m.fabric.dispatch("TEST-NODE-A", dict(txn, authorization="GRANTED"))["outcome"],
                         "REJECTED")
        r = self.m.send("TEST-NODE-A", "TEST-NODE-B", self.cap_ab, cls="PUBLIC")   # declared INTERNAL on the route
        self.assertIn("CLASSIFICATION_MISMATCH", r.get("reasons", []))


class Containment(unittest.TestCase):
    """State-changing proofs: each gets its own mesh."""

    def setUp(self):
        self.meshes = []

    def tearDown(self):
        for m in self.meshes:
            m.destroy()

    def mesh(self, **kw):
        m = Mesh(**kw)
        self.meshes.append(m)
        return m

    def test_m02_write_requires_founder_and_evidence_order_is_true(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"note": "n1"})
        self.assertEqual(r["outcome"], "FOUNDER_CONFIRMATION_REQUIRED")
        self.assertNotIn("REMOTE_EXECUTING", r["states"])
        done = m.fabric.confirm(F.sign_challenge(m.fk, r["challenge"]))
        self.assertEqual(done["outcome"], "COMPLETE", done.get("reasons"))
        self.assertEqual(done["confirmationStatus"], "FOUNDER_CONFIRMATION_ENTERED")
        s = done["states"]
        self.assertIn("FOUNDER_CONFIRMATION_ENTERED", s)
        self.assertLess(s.index("FOUNDER_CONFIRMATION_ENTERED"), s.index("REMOTE_EXECUTING"))
        self.assertEqual(done["response"]["recorded"], True)

    def test_m03_forged_and_replayed_founder_confirmation_at_the_edge(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"note": "n"})
        bad = m.fabric.confirm(F.sign_challenge(m.gk, r["challenge"]))
        self.assertIn("FOUNDER_SIGNATURE_INVALID: does not verify over the challenge this Edge issued", bad.get("reasons", []))
        good = F.sign_challenge(m.fk, r["challenge"])
        self.assertEqual(m.fabric.confirm(good)["outcome"], "COMPLETE")
        r2, _ = m.fabric.edges["TEST-NODE-B"].call("confirm", {"challengeId": good["challengeId"],
                                                               "signer": good["signer"],
                                                               "signature": good["signature"], "payload": {"note": "n"}})
        self.assertIn("REPLAY: this Founder confirmation was already used", r2.get("reasons", []))

    def test_m04_payload_swapped_after_founder_confirmation(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"note": "what the Founder saw"})
        signed, _ = m.fabric._pending[r["challenge"]["challengeId"]]
        signed["payload"] = {"note": "something else"}
        done = m.fabric.confirm(F.sign_challenge(m.fk, r["challenge"]))
        self.assertEqual(done["outcome"], "REFUSED")
        self.assertTrue(any("manifest changed after the human saw it" in x for x in done.get("reasons", [])))
        self.assertNotIn("REMOTE_EXECUTING", done["states"])

    def test_m06_node_lying_about_its_identity(self):
        m = self.mesh(nodes=("TEST-NODE-L", "TEST-NODE-B"), modes={"TEST-NODE-L": "claims_mind"}, with_mind=False)
        m.route("R-L-B", "TEST-NODE-L", "TEST-NODE-B")
        r = m.send("TEST-NODE-L", "TEST-NODE-B", m.grant("R-L-B"))
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("SOURCE_IDENTITY_MISMATCH: this Edge guards TEST-NODE-L, the transaction claims MIND",
                      r.get("reasons", []))

    def test_m07_replay_and_usage_count(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B", uses=1)
        args = {"transactionId": "UBR-" + "3" * 32, "correlationId": "c", "destination": "TEST-NODE-B",
                "operation": "read_summary", "target": "t", "payload": {}, "capability": cap, "principal": "op",
                "workspace": "w1", "classification": "INTERNAL", "policyVersion": m.core.policy_version}
        txn, _ = m.fabric.nodes["TEST-NODE-A"].call("originate", args)
        self.assertEqual(m.fabric.dispatch("TEST-NODE-A", txn)["outcome"], "COMPLETE")
        again = m.fabric.dispatch("TEST-NODE-A", txn)
        self.assertIn("REPLAY: transaction %s was already accepted here" % txn["transactionId"], again.get("reasons", []))
        states = m.core.evidence.transaction(txn["transactionId"])        # each presentation is evidenced
        self.assertEqual(states.count("RECEIVED"), 2)
        self.assertEqual(states[0], "RECEIVED")
        from umbrella.mesh.observatory import Observatory
        seen = Observatory(m.core.evidence.path, m.core.twin()).transaction(txn["transactionId"])
        self.assertEqual((seen["principal"], seen["sourceNode"], seen["destinationNode"]),
                         ("op", "TEST-NODE-A", "TEST-NODE-B"))
        fresh = m.send("TEST-NODE-A", "TEST-NODE-B", cap)
        self.assertIn("CAPABILITY_EXHAUSTED: 1 of 1 uses", fresh.get("reasons", []))

    def test_m08_expired_capability(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B", ttl=0.5)
        time.sleep(1.0)
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap)
        self.assertIn("CAPABILITY_EXPIRED", r.get("reasons", []))

    def test_m09_revoking_one_route_leaves_other_arms_intact(self):
        m = self.mesh()
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        m.route("R-A-C", "TEST-NODE-A", "TEST-NODE-C")
        ab, ac = m.grant("R-A-B"), m.grant("R-A-C")
        m.do({"kind": "REVOKE_ROUTE", "route_id": "R-A-B"})
        r = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("ROUTE_REVOKED", r.get("reasons", []))
        self.assertEqual(r["states"][-1], "REFUSED")
        self.assertEqual(m.send("TEST-NODE-A", "TEST-NODE-C", ac)["outcome"], "COMPLETE")
        self.assertEqual(m.ask_mind()["outcome"], "ANSWERED")

    def test_m10_isolation_is_contained_in_both_directions(self):
        m = self.mesh()
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        m.route("R-A-C", "TEST-NODE-A", "TEST-NODE-C")
        ab, ac = m.grant("R-A-B"), m.grant("R-A-C")
        m.do({"kind": "ISOLATE_NODE", "node_id": "TEST-NODE-B"})
        r = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        self.assertIn("NODE_ISOLATED: TEST-NODE-B", r.get("reasons", []))
        self.assertEqual(m.send("TEST-NODE-A", "TEST-NODE-C", ac)["outcome"], "COMPLETE")
        self.assertEqual(m.ask_mind()["outcome"], "ANSWERED")
        m.do({"kind": "ISOLATE_NODE", "node_id": "MIND"})
        r = m.ask_mind()
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("NODE_ISOLATED: MIND", r.get("reasons", []))
        self.assertEqual(r["systemResults"], [])
        self.assertEqual(m.send("TEST-NODE-A", "TEST-NODE-C", ac)["outcome"], "COMPLETE")
        m.do({"kind": "RESTORE_NODE", "node_id": "MIND"})
        self.assertEqual(m.ask_mind()["outcome"], "ANSWERED")

    def test_m11_stale_downgraded_and_expired_policy_fail_closed(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        old_b = m.core.policy_for("TEST-NODE-B")
        c = m.core.propose({"kind": "REGISTER_NODE", "node_id": "TEST-NODE-Z", "node_type": "SYNTHETIC_TEST_NODE"})
        m.core.commit(F.sign_challenge(m.fk, c))
        m.fabric.edges["TEST-NODE-A"].call("install_policy", {"bundle": m.core.policy_for("TEST-NODE-A")})
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap)                        # B was never told about the change
        self.assertTrue(any(x.startswith("POLICY_STALE_AT_EDGE") for x in r.get("reasons", [])), r.get("reasons", []))
        m.fabric.push_policies()
        r, _ = m.fabric.edges["TEST-NODE-B"].call("install_policy", {"bundle": old_b})
        self.assertTrue(any(x.startswith("POLICY_DOWNGRADE") for x in r.get("reasons", [])))
        m.core.policy_ttl = -1
        r, _ = m.fabric.edges["TEST-NODE-B"].call("install_policy", {"bundle": m.core.policy_for("TEST-NODE-B")})
        self.assertIn("POLICY_EXPIRED", r.get("reasons", []))

    def test_m15_no_impersonation_of_real_products_or_mind(self):
        m = self.mesh(nodes=(), with_mind=False)
        for name in ("CYBERKIDZ", "MIND", "TEST-NODE-mind", "HQ"):
            with self.assertRaises(CoreRefused):
                m.do({"kind": "REGISTER_NODE", "node_id": name, "node_type": "SYNTHETIC_TEST_NODE"})
        m.do({"kind": "REGISTER_NODE", "node_id": "TEST-NODE-X", "node_type": "SYNTHETIC_TEST_NODE"})
        with self.assertRaises(CoreRefused):                                  # handshake claims CYBERKIDZ
            m.do(m.fabric.attach_synthetic("TEST-NODE-X", "claims_real"))
        with self.assertRaises(CoreRefused):                                  # MIND with a wrong identity
            m.do({"kind": "CONNECT_NODE", "node_id": "MIND", "edge_id": "E", "edge_key": None,
                  "identity": {"commit": "0" * 40, "tree": "0" * 40}})
        with self.assertRaises(CoreRefused):                                  # a real product with no artefact
            m.do({"kind": "CONNECT_NODE", "node_id": "CYBERKIDZ", "edge_id": "E", "edge_key": None,
                  "identity": {"commit": "0" * 40, "tree": "0" * 40}})
        with self.assertRaises(CoreRefused):                                  # no corridor to a KNOWN product
            m.do({"kind": "ADD_ROUTE", "route_id": "R-X-HK", "source": "TEST-NODE-X", "destination": "HEALTHKIDZ",
                  "operations": OPS})

    def test_m16_core_changes_need_a_fresh_founder_signature(self):
        m = self.mesh(nodes=(), with_mind=False, change_ttl=0.5)
        c = m.core.propose({"kind": "REGISTER_NODE", "node_id": "TEST-NODE-Q", "node_type": "SYNTHETIC_TEST_NODE"})
        with self.assertRaises(CoreRefused) as e:
            m.core.commit(F.sign_challenge(m.gk, c))
        self.assertIn("Founder signature does not verify", str(e.exception))
        good = F.sign_challenge(m.fk, c)
        m.core.commit(good)
        with self.assertRaises(CoreRefused) as e:
            m.core.commit(good)
        self.assertIn("REPLAY", str(e.exception))
        c2 = m.core.propose({"kind": "REGISTER_NODE", "node_id": "TEST-NODE-R", "node_type": "SYNTHETIC_TEST_NODE"})
        time.sleep(1.0)
        with self.assertRaises(CoreRefused) as e:
            m.core.commit(F.sign_challenge(m.fk, c2))
        self.assertIn("EXPIRED", str(e.exception))
        self.assertNotIn("TEST-NODE-R", m.core.graph.data["nodes"])

    def test_m17_evidence_survives_restart_holds_no_secrets_and_refuses_tampering(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"note": "SECRET-NOTE-TEXT"})
        m.fabric.confirm(F.sign_challenge(m.fk, r["challenge"]))
        path = m.core.evidence.path
        reopened = TrustCore(os.path.join(m.dir, "core"), m.fpub)
        self.assertEqual(reopened.evidence.transaction(r["transactionId"])[-1], "COMPLETE")
        with open(path) as f:
            blob = f.read()
        with open(os.path.join(m.dir, "core", "core.key")) as f:
            core_key = f.read().strip()
        for secret in ("SECRET-NOTE-TEXT", "raw_history", core_key):
            self.assertNotIn(secret, blob)
        lines = blob.splitlines()
        with open(path, "w") as f:
            f.write("\n".join(lines[:3] + lines[4:]) + "\n")
        with self.assertRaises(LedgerCorrupt):
            Ledger(path, event_types=MESH_EVENTS)

    def test_m18_malformed_destination_response_is_refused(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-M"), modes={"TEST-NODE-M": "malformed"}, with_mind=False)
        m.route("R-A-M", "TEST-NODE-A", "TEST-NODE-M")
        r = m.send("TEST-NODE-A", "TEST-NODE-M", m.grant("R-A-M"))
        self.assertEqual(r["outcome"], "REFUSED")
        self.assertIn("MALFORMED_RESPONSE: the destination did not return the declared fields ['movement_minutes']",
                      r.get("reasons", []))
        self.assertNotIn("response", r)

    def test_m19_unavailable_destination_and_node_removal(self):
        m = self.mesh(with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        m.route("R-A-C", "TEST-NODE-A", "TEST-NODE-C")
        ab, ac = m.grant("R-A-B"), m.grant("R-A-C")
        first = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        m.fabric.nodes["TEST-NODE-B"].worker.proc.kill()
        m.fabric.nodes["TEST-NODE-B"].worker.proc.wait()
        down = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        self.assertEqual(down["outcome"], "REFUSED")
        self.assertTrue(any(x.startswith("DESTINATION_FAILED") for x in down.get("reasons", [])))
        self.assertNotIn("COMPLETE", down["states"])
        m.do({"kind": "REMOVE_NODE", "node_id": "TEST-NODE-B"})
        self.assertEqual(m.core.graph.data["routes"]["R-A-B"]["state"], "REVOKED")
        self.assertEqual(m.send("TEST-NODE-A", "TEST-NODE-C", ac)["outcome"], "COMPLETE")
        self.assertIsNone(m.core.evidence.verify())
        self.assertEqual(m.core.evidence.transaction(first["transactionId"])[-1], "COMPLETE")

    def test_m22_revoking_the_mind_route_refuses_the_mind_arm(self):
        m = self.mesh(nodes=())
        m.do({"kind": "REVOKE_ROUTE", "route_id": "R-FOUNDER-MIND"})
        r = m.ask_mind()
        self.assertEqual(r["outcome"], "READ_REFUSED")
        self.assertIn("ROUTE_REVOKED: FOUNDER_CHANNEL -> MIND", r.get("reasons", []))



class _CoreDown:
    """Stands in for an unavailable Trust Core: touching it in any way is an error the test reports."""

    def __getattr__(self, name):
        raise RuntimeError("TRUST CORE UNAVAILABLE (touched: %s)" % name)


class Resilience(unittest.TestCase):
    def setUp(self):
        self.meshes = []

    def tearDown(self):
        for m in self.meshes:
            m.destroy()

    def mesh(self, **kw):
        m = Mesh(**kw)
        self.meshes.append(m)
        return m

    def test_e01_core_down_data_plane_continues_and_control_plane_stops(self):
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        cap = m.grant("R-A-B")
        real_core, m.fabric.core = m.fabric.core, _CoreDown()
        try:
            try:
                read = m.send("TEST-NODE-A", "TEST-NODE-B", cap)
                w = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"note": "core down"})
                done = m.fabric.confirm(F.sign_challenge(m.fk, w["challenge"]))
            except RuntimeError as e:
                self.fail("the data plane touched the Trust Core: %s" % e)
            self.assertEqual(read.get("outcome"), "COMPLETE")
            self.assertEqual(done.get("outcome"), "COMPLETE")
            self.assertEqual(read["provenance"]["coreOnDataPath"], False)
            with self.assertRaises(RuntimeError):                       # no policy push is possible
                m.fabric.push_policies()
        finally:
            m.fabric.core = real_core

    def test_e02_restarted_edge_is_refused_until_founder_rebind(self):
        m = self.mesh(with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        m.route("R-B-C", "TEST-NODE-B", "TEST-NODE-C")
        ab, bc = m.grant("R-A-B"), m.grant("R-B-C")
        args = {"transactionId": "UBR-" + "4" * 32, "correlationId": "c", "destination": "TEST-NODE-B",
                "operation": "read_summary", "target": "t", "payload": {}, "capability": ab, "principal": "op",
                "workspace": "w1", "classification": "INTERNAL", "policyVersion": m.core.policy_version}
        before, _ = m.fabric.nodes["TEST-NODE-A"].call("originate", args)
        self.assertEqual(m.fabric.dispatch("TEST-NODE-A", before).get("outcome"), "COMPLETE")
        rebind = m.fabric.restart_edge("TEST-NODE-B")
        m.fabric.push_policies()
        r = m.send("TEST-NODE-B", "TEST-NODE-C", bc)                      # new key, not yet bound
        self.assertIn("SOURCE_EDGE_SIGNATURE_INVALID: not signed by the source node's bound Edge", r.get("reasons", []))
        replay = m.fabric.dispatch("TEST-NODE-A", before)                  # replay records survive the restart
        self.assertIn("REPLAY: transaction %s was already accepted here" % before["transactionId"],
                      replay.get("reasons", []))
        with self.assertRaises(CoreRefused):                              # a re-bind is not a new identity
            m.do(dict(rebind, identity={"node_id": "TEST-NODE-B", "node_type": "SOMETHING_ELSE"}))
        m.do(rebind)
        self.assertEqual(m.send("TEST-NODE-B", "TEST-NODE-C", bc).get("outcome"), "COMPLETE")

    def test_e03_discovered_node_is_not_trusted(self):
        m = self.mesh(nodes=("TEST-NODE-A",), with_mind=False)
        m.do({"kind": "REGISTER_NODE", "node_id": "TEST-NODE-D", "node_type": "SYNTHETIC_TEST_NODE"})
        self.assertEqual(m.core.twin()["nodes"]["TEST-NODE-D"]["presence"], "DISCOVERED_UNTRUSTED")
        with self.assertRaises(CoreRefused) as e:
            m.route("R-A-D", "TEST-NODE-A", "TEST-NODE-D")
        self.assertIn("routes exist only between CONNECTED nodes", str(e.exception))

    def test_f01_observatory_reconstructs_and_explains_from_evidence(self):
        from umbrella.mesh.observatory import Observatory
        m = self.mesh()
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        m.route("R-C-B", "TEST-NODE-C", "TEST-NODE-B")
        m.do({"kind": "REVOKE_ROUTE", "route_id": "R-C-B"})                # a revoked writer is not a writer
        ab = m.grant("R-A-B")
        ok = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        bad = m.send("TEST-NODE-A", "TEST-NODE-B", ab, principal="intruder")
        obs = Observatory(m.core.evidence.path, m.core.twin())
        t = obs.transaction(ok["transactionId"])
        self.assertEqual([x["state"] for x in t["timeline"]], ok["states"])
        self.assertEqual(obs.explain(ok["transactionId"])["decision"], "ALLOWED")
        ex = obs.explain(bad["transactionId"])
        self.assertEqual((ex["decision"], ex["gate"]), ("DENIED", "UMBRELLA-EDGE-TEST-NODE-A"))
        self.assertIn("CAPABILITY_MISMATCH: principal", ex["reasons"])
        self.assertIn(bad["transactionId"], [b["transactionId"] for b in obs.blocked()])
        self.assertEqual([w["route"] for w in obs.who_can_write("TEST-NODE-B")], ["R-A-B"])
        mind_writers = obs.who_can_write("MIND")
        self.assertEqual([w["source"] for w in mind_writers], ["FOUNDER_CHANNEL"])
        self.assertIn("UMBRELLA_ENFORCED", mind_writers[0]["requires"])
        self.assertEqual(obs.explain("UBR-never")["decision"], "UNKNOWN")
        self.assertEqual(obs.network()["nodes"]["CYBERKIDZ"]["presence"], "KNOWN_PRODUCT")

    def test_g01_cockpit_export_is_exactly_the_evidence(self):
        """THE VISUALISATION MAY NEVER BE MORE CONFIDENT THAN THE MACHINE: every timeline, every refusal, the graph."""
        from umbrella.mesh.observatory import Observatory
        m = self.mesh()
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        ab = m.grant("R-A-B")
        ok = m.send("TEST-NODE-A", "TEST-NODE-B", ab)
        no = m.send("TEST-NODE-A", "TEST-NODE-B", ab, principal="intruder")
        w = m.send("TEST-NODE-A", "TEST-NODE-B", ab, op="write_note", payload={"note": "EXPORT-SECRET"})
        m.fabric.confirm(F.sign_challenge(m.fk, w["challenge"]))
        snap = Observatory(m.core.evidence.path, m.core.twin()).export("t", {"umbrellaCommit": "test"})
        self.assertIs(snap["live"], False)
        for t in snap["transactions"]:
            self.assertEqual([x["state"] for x in t["timeline"]], m.core.evidence.transaction(t["transactionId"]))
        self.assertEqual([b["transactionId"] for b in snap["blocked"]], [no["transactionId"]])
        self.assertEqual({k: v["state"] for k, v in snap["network"]["nodes"].items()},
                         {k: v["state"] for k, v in m.core.graph.data["nodes"].items()})
        for real in ("CYBERKIDZ", "HEALTHKIDZ", "LION_LAND", "CAPTAIN_COMMANDER", "HOLLYWOOD_ZERO", "HQ"):
            self.assertEqual(snap["reach"][real], [])
            self.assertEqual(snap["writers"][real], [])
        self.assertEqual(snap["network"]["authority"], "NONE -- observation only")
        self.assertNotIn("EXPORT-SECRET", json.dumps(snap))
        self.assertIn(ok["transactionId"], [t["transactionId"] for t in snap["transactions"]])

    def test_f02_observatory_writes_nothing_and_holds_no_authority(self):
        import hashlib
        from umbrella.mesh import observatory as OB
        m = self.mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"), with_mind=False)
        m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
        r = m.send("TEST-NODE-A", "TEST-NODE-B", m.grant("R-A-B"))
        with open(m.core.evidence.path, "rb") as f:
            before = hashlib.sha256(f.read()).hexdigest()
        obs = OB.Observatory(m.core.evidence.path, m.core.twin())
        for q in (lambda: obs.network(), lambda: obs.transaction(r["transactionId"]), lambda: obs.blocked(),
                  lambda: obs.explain(r["transactionId"]), lambda: obs.who_can_write("TEST-NODE-B"),
                  lambda: obs.reach("TEST-NODE-A")):
            q()
        with open(m.core.evidence.path, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), before)
        net = obs.network()
        net["nodes"]["TEST-NODE-B"]["state"] = "ISOLATED"
        self.assertEqual(m.core.graph.node("TEST-NODE-B")["state"], "CONNECTED")
        with open(OB.__file__) as f:
            src = f.read()
        for forbidden in ("from .core", "from .fabric", "TrustCore", "Fabric(", "propose(", "commit(",
                          "install_policy"):
            self.assertNotIn(forbidden, src)


if __name__ == "__main__":
    unittest.main()
