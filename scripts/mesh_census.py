#!/usr/bin/env python3
"""TRUST MESH DISCOVERY -- derives the census and registers from machine truth, never from memory.

Reads: umbrella/manifests.py, tests/test_umbrella.py (test names), tests/mutation.py (mutants and owners),
git tags, evidence/*.json. Writes docs/trust-mesh/*.json. Nothing here grants, routes or connects anything.
"""
import ast
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from umbrella import manifests as M  # noqa: E402
from umbrella.protocol import PROTOCOL_VERSION, FIELDS, INBOUND_TYPES  # noqa: E402
from umbrella.ledger import EVENT_TYPES  # noqa: E402
from umbrella.orchestrator import OUTCOMES  # noqa: E402
import mutation as MU  # noqa: E402

OUT = os.path.join(ROOT, "docs", "trust-mesh")
# The ten discovery-phase proposals, with what now owns each (None = still unproven).
PROPOSED_INVARIANTS = [
    ("a product cannot bypass its Edge gate", "Phase A/B", "MM20"),
    ("route existence does not imply permission", "Phase A", "MM04"),
    ("permission for route A does not permit route B", "Phase A", "MM04"),
    ("one product cannot inherit another product's capability", "Phase C/D (synthetic ceiling)", "MM04"),
    ("isolating one product does not modify another product", "Phase E", "MM13"),
    ("removing a node preserves unrelated historical evidence", "Phase E", "MR06"),
    ("discovery never implies trust (DISCOVERED_UNTRUSTED)", "Phase A", "MR05"),
    ("an Edge with unverifiable policy fails closed for protected operations", "Phase A", "MM11"),
    ("the Digital Twin grants nothing", "Phase F", "MM26"),
    ("observability endpoints have no mutation authority", "Phase F", "MR07"),
]
NO_ARTEFACT = "no frozen artefact, interface contract or transport has been supplied to this programme"


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def tests():
    out = []
    for mod in ("test_umbrella", "test_mesh", "test_synergy", "test_federation", "test_portfolio", "test_captain", "test_work", "test_safety", "test_journeys", "test_knowledge", "test_lab", "test_founder_kit", "test_degraded", "test_intake", "test_cockpit", "test_policy", "test_packets", "test_content", "test_notech", "test_secrets", "test_writer", "test_derived", "test_founder_keys", "test_integrity", "test_core", "test_orchestra", "test_kernel", "test_mission", "test_control", "test_resilience", "test_phase8", "test_evidence", "test_recovery", "test_onboarding", "test_console", "test_compiler", "test_monitor", "test_chaos", "test_triad", "test_policy_compiler", "test_queue1", "test_signing", "test_offline_replay"):
        with open(os.path.join(ROOT, "tests", mod + ".py")) as f:
            tree = ast.parse(f.read())
        out += ["%s.%s.%s" % (mod, c.name, fn.name) for c in tree.body if isinstance(c, ast.ClassDef)
                for fn in c.body if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")]
    return sorted(out)


def node(pid, kind, state, why, **kw):
    return dict({"product_id": pid, "node_type": kind, "mesh_state": state, "why": why}, **kw)


def main():
    os.makedirs(OUT, exist_ok=True)
    mind, wbx = M.get("MIND"), M.get("WHITEBOXX")
    ev_gate = json.load(open(os.path.join(ROOT, "evidence", "gate-results.json")))
    ev_mut = json.load(open(os.path.join(ROOT, "evidence", "mutation-results.json")))
    tags = {t: git("rev-parse", "--short", t + "^{commit}") for t in git("tag", "-l").split()}

    nodes = [
        node("MIND", "SOVEREIGN_PRODUCT", "CONNECTED_REFERENCE_NODE",
             "frozen candidate verified in Phase 0; Platform API 1.3.0 reached through the MIND adapter",
             identity=mind["candidateIdentity"], role=mind["role"],
             protocol={"PLATFORM_API_VERSION": mind["protocolVersions"]["PLATFORM_API_VERSION"]},
             edge_gate="NONE -- today protected by the UMBRELLA MIND adapter + WHITEBOXX backbone gate, not by an Edge node"),
        node("WHITEBOXX", "AUTHORITY_ENGINE", "CONNECTED_AS_AUTHORITY_ENGINE",
             "frozen backbone (session, BackboneRequest, AuthorityEnvelope, execute) runs in the UMBRELLA WHITEBOXX adapter process",
             identity=wbx["candidateIdentity"], role=wbx["role"],
             core="NOT_BUILT -- no policy distribution, product registry, cross-node revocation or isolation exists in any frozen WHITEBOXX tree",
             edge="NOT_BUILT -- no Edge enforcement node exists in any frozen WHITEBOXX tree",
             federation_self_census="WHITEBOXX FEDERATION-0 (tag federation-01-reconnaissance): FEDERATION TRANSPORT NOT_CONFIGURED; integration blocked pending six Founder-supplied artefacts"),
        node("UMBRELLA", "FABRIC", "PRESENT",
             "routing, Founder channel, session capabilities, write gateway, ledger", identity={"tags": tags}),
        node("FOUNDER_CHANNEL", "PRINCIPAL_CHANNEL", "PRESENT",
             "Ed25519 signatures over adapter-issued challenges; ceiling FOUNDER_CONFIRMATION_ENTERED"),
    ]
    for pid in ("CYBERKIDZ", "HEALTHKIDZ", "LION_LAND", "CAPTAIN_COMMANDER", "HOLLYWOOD_ZERO", "HQ"):
        extra = {}
        if pid == "CAPTAIN_COMMANDER":
            extra["note"] = ("MIND shares git ancestry with Captain Commander (3018537); MIND's own "
                             "MIND-REPOSITORY-INDEPENDENCE.md says that is provenance, not an interface")
        if pid == "HOLLYWOOD_ZERO":
            extra["note"] = "MIND's HZ read adapter answers NOT CONNECTED; no HZ service exists"
        nodes.append(node(pid, "SOVEREIGN_PRODUCT", "REGISTERED_NAME_ONLY / NOT_CONNECTED", NO_ARTEFACT, **extra))

    routes = []
    for cid, cap in sorted(mind["capabilities"].items()):
        routes.append({"route_id": "R-%s" % cid.upper().replace(".", "-"), "source": "FOUNDER_CHANNEL / CLIENT",
                       "fabric": "UMBRELLA", "authority": "WHITEBOXX backbone (adapter process)",
                       "destination": "MIND", "operation": cid, "kind": cap["kind"], "requires": cap["requires"],
                       "enforcement": cap.get("enforcement", "WHITEBOXX read gate"), "state": "PROVEN",
                       "evidence": "tests/test_umbrella.py; evidence/gate-results.json"})
    routes.append({"route_id": "R-ANY-PRODUCT-TO-PRODUCT", "state": "NONE",
                   "why": "no second sovereign product with an interface contract exists; no Edge-to-Edge route can be real"})

    authority = {"principals": {"founder": "role founder (Ed25519 key); may confirm protected actions",
                                "principal": "any other registered key; may open sessions and read within scope"},
                 "capabilities": {cid: {"system": sid, "kind": cap["kind"],
                                        "requires": cap.get("requires", ["(authority capability)"]),
                                        "enforcement": cap.get("enforcement")}
                                  for sid, man in (("MIND", mind), ("WHITEBOXX", wbx))
                                  for cid, cap in man["capabilities"].items()},
                 "never": ["MIND output as authority (M13)", "WHITEBOXX output as reasoning (M14)",
                           "session id as authority (F-U7)", "confirm_by_human() as evidence of a human act (F-W3)",
                           "UMBRELLA-authored results (M12)"]}

    invariants = [{"invariant": name.split(" ", 1)[1], "mutant": name.split(" ", 1)[0], "owner_test": owner,
                   "file": path, "status": "ENFORCED"} for name, path, _, owner in MU.MUTANTS]
    killed = {m["mutant"].split(" ", 1)[0]: m["verdict"] for m in ev_mut["mutants"]}
    for inv in invariants:
        inv["last_verdict"] = killed.get(inv["mutant"], "NOT_RUN")
    owners = {name.split(" ", 1)[0]: owner for name, _, _, owner in MU.MUTANTS}
    for text, phase, mutant in PROPOSED_INVARIANTS:
        invariants.append({"invariant": text, "phase": phase, "mutant": mutant,
                           "status": "ENFORCED" if mutant else "PROPOSED",
                           "owner_test": owners.get(mutant), "origin": "discovery proposal",
                           "last_verdict": killed.get(mutant, "NOT_RUN") if mutant else "NOT_BUILT"})

    census = {
        "derived_from": "scripts/mesh_census.py over the repository at %s" % git("rev-parse", "--short", "HEAD"),
        "umbrella_tags": tags,
        "protocol": {"version": PROTOCOL_VERSION, "envelope_fields": sorted(FIELDS), "inbound_types": list(INBOUND_TYPES),
                     "outcomes": list(OUTCOMES), "ledger_event_types": list(EVENT_TYPES)},
        "tests": {"count": len(tests()), "names": tests()},
        "last_evidence": {"gate": ev_gate["gate"], "tested_commit": ev_gate["umbrella_head_at_run"][:7],
                          "tests_per_run": [r["ran"] for r in ev_gate["runs"]],
                          "mutants": ev_mut["counts"], "controls": len(ev_mut["controls"])},
        "nodes": {n["product_id"]: n["mesh_state"] for n in nodes},
        "routes_proven": [r["route_id"] for r in routes if r["state"] == "PROVEN"],
        "product_to_product_routes": 0,
    }
    for name, obj in (("TRUST-MESH-CENSUS", census), ("NODE-REGISTRY", nodes), ("ROUTE-REGISTER", routes),
                      ("AUTHORITY-MATRIX", authority), ("INVARIANT-REGISTER", invariants)):
        with open(os.path.join(OUT, name + ".json"), "w") as f:
            json.dump(obj, f, indent=1, sort_keys=True)
    print(json.dumps({"tests": census["tests"]["count"], "invariants": len(invariants), "nodes": len(nodes),
                      "routes_proven": len(census["routes_proven"]), "last": census["last_evidence"]}))


if __name__ == "__main__":
    main()
