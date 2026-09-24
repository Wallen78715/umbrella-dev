#!/usr/bin/env python3
"""A REAL RECORDED RUN for the Observatory: real MIND, real frozen WHITEBOXX backbone in every Edge, synthetic
TEST-NODE-A/B/C. Every transaction below actually executes; the snapshot is then built from the evidence alone.
Writes evidence/observatory-snapshot.json. Synthetic proof ceiling applies."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_mesh import Mesh, F  # noqa: E402
from umbrella.mesh.observatory import Observatory  # noqa: E402

m = Mesh(nodes=("TEST-NODE-A", "TEST-NODE-B", "TEST-NODE-C"))
try:
    m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
    m.route("R-A-C", "TEST-NODE-A", "TEST-NODE-C")
    m.route("R-B-C", "TEST-NODE-B", "TEST-NODE-C")
    ab, ac, bc = m.grant("R-A-B"), m.grant("R-A-C"), m.grant("R-B-C")
    m.send("TEST-NODE-A", "TEST-NODE-B", ab)                                           # allowed read
    w = m.send("TEST-NODE-A", "TEST-NODE-B", ab, op="write_note", payload={"note": "hello"})
    m.fabric.confirm(F.sign_challenge(m.fk, w["challenge"]))                           # Founder-confirmed write
    m.send("TEST-NODE-A", "TEST-NODE-B", ab, principal="intruder")                     # wrong principal
    args = {"transactionId": "UBR-" + os.urandom(16).hex(), "correlationId": "c", "destination": "TEST-NODE-B",
            "operation": "read_summary", "target": "t", "payload": {}, "capability": ab, "principal": "op",
            "workspace": "w1", "classification": "INTERNAL", "policyVersion": m.core.policy_version}
    txn, _ = m.fabric.nodes["TEST-NODE-A"].call("originate", args)
    m.fabric.dispatch("TEST-NODE-A", txn)
    m.fabric.dispatch("TEST-NODE-A", txn)                                               # replay
    m.do({"kind": "REVOKE_ROUTE", "route_id": "R-B-C"})
    m.send("TEST-NODE-B", "TEST-NODE-C", bc)                                           # revoked corridor
    m.do({"kind": "ISOLATE_NODE", "node_id": "TEST-NODE-C"})
    m.send("TEST-NODE-A", "TEST-NODE-C", ac)                                           # isolated node
    mind = m.ask_mind("what is the coverage status?")
    rows = []
    def walk(o):
        if isinstance(o, dict):
            if "scene_ref" in o and "state" in o:
                rows.append({"scene_ref": o["scene_ref"], "state": o["state"]})
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(mind["systemResults"][0]["output"]["structured"])
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    snap = Observatory(m.fabric.evidence.path, m.core.twin()).export(
        time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), {"umbrellaCommit": head, "scenario": "scripts/observatory_scenario.py"})
    snap["mind"] = {"question": "what is the coverage status?", "outcome": mind["outcome"],
                    "producedBy": mind["provenance"]["producedBy"], "authorityBy": mind["provenance"]["authorityBy"],
                    "coverage": rows, "resultDigest": mind["systemResults"][0]["resultDigest"],
                    "note": "values copied verbatim from MIND's output in this run; the Phase 1A ledger holds its digest"}
finally:
    m.destroy()
with open(os.path.join(ROOT, "evidence", "observatory-snapshot.json"), "w") as f:
    json.dump(snap, f, indent=1, sort_keys=True)
print(json.dumps({"transactions": len(snap["transactions"]), "blocked": len(snap["blocked"]),
                  "decisions": [t["explanation"]["decision"] for t in snap["transactions"]],
                  "mind": [snap["mind"]["outcome"], snap["mind"]["coverage"]]}))
