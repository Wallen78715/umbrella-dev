#!/usr/bin/env python3
"""EXPERIMENTS (Order 02 §055) and the CAPABILITY GRAPH (§053). Maturity is a claim like any other: every level above
X3 needs evidence that exists; X5 needs hostile-test evidence; X7 (a product capability) needs a Founder decision."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATURITY = ("X0_IDEA", "X1_CONTRACT", "X2_SIMULATED", "X3_PROTOTYPE", "X4_TESTED", "X5_HOSTILE_TESTED",
            "X6_GRADUATION_CANDIDATE", "X7_PRODUCT_CAPABILITY")

EXPERIMENTS = [
    {"id": "X-01", "name": "Umbrella measures another system's claim about itself (WHITEBOXX kernel reachability)",
     "maturity": "X4_TESTED", "evidence": ["evidence/experiments/wbx-kernel-mutants.json"], "hostileEvidence": [],
     "result": "WHITEBOXX claim CORRECT (343/343); historically asserted, not measured; negative control passed"},
    {"id": "PATTERN-001", "name": "External claim validation, project-agnostic",
     "maturity": "X4_TESTED", "evidence": ["evidence/experiments/claim-validation.json", "tests/test_lab.py"],
     "hostileEvidence": [], "result": "WHITEBOXX 343/343 and Umbrella 193+/all CORRECT; can say FALSE and INCOMPLETE"},
    {"id": "X-02", "name": "UI autorepair: visual QA -> job -> branch -> minimal fix -> QA -> approval -> publication",
     "maturity": "X4_TESTED", "evidence": ["evidence/experiments/ui/qa-before.json", "evidence/experiments/ui/qa-after.json",
                                           "evidence/publications.json"], "hostileEvidence": [],
     "result": "24 contrast failures fixed in 5 CSS lines; published byte-identical after Founder ruling R-02-002"},
    {"id": "X-03", "name": "Captain explains a federation packet with its real world model (throwaway instance)",
     "maturity": "X4_TESTED", "evidence": ["tests/test_captain.py"], "hostileEvidence": [],
     "result": "provenance VERIFIED, advice ASSERTED and not sure, unknowns kept; without WHITEBOXX sure of nothing"},
    {"id": "X-04", "name": "Proof-carrying work: every job leaves base, branch, scope check, proofs and trail",
     "maturity": "X4_TESTED", "evidence": ["docs/portfolio/packets/JOB-0007.json", "tests/test_packets.py"],
     "hostileEvidence": [], "result": "packets for JOB-0002, 0006, 0007 verify by recomputation; a re-sealed forgery "
     "(diff, files, scope, evidence hash, trail) is caught; a packet with unknown commits is refused"},
]


def check(experiments, decisions=()):
    v = []
    for e in experiments:
        lvl = MATURITY.index(e["maturity"])
        if lvl > MATURITY.index("X3_PROTOTYPE"):
            for p in e["evidence"]:
                if not os.path.exists(os.path.join(ROOT, p)):
                    v.append("%s claims %s but its evidence %s does not exist" % (e["id"], e["maturity"], p))
        if lvl >= MATURITY.index("X5_HOSTILE_TESTED") and not e["hostileEvidence"]:
            v.append("%s claims %s without hostile-test evidence" % (e["id"], e["maturity"]))
        if e["maturity"] == "X7_PRODUCT_CAPABILITY" and e["id"] not in decisions:
            v.append("%s claims X7 without a Founder decision" % e["id"])
    return v


def capability_graph(registry_dir):
    """Which project demonstrably HAS which capability (with evidence); unknown for projects not present."""
    have = {
        "AI reasoning": [("MIND", "1361 tests reproduced at intake; Platform API 1.3.0")],
        "verification / provenance": [("WHITEBOXX", "kernel re-qualified 24/24; claim verdicts"), ("UMBRELLA", "signed claims, hash-chained ledgers")],
        "mutation testing": [("UMBRELLA", "mutation + reachability campaigns"), ("WHITEBOXX", "343 kernel mutants re-killed (X-01)"),
                             ("CAPTAIN_MIND", "mutation counts recorded in its ledger (claims, not reproduced)")],
        "recovery / clean room": [("UMBRELLA", "clean rooms from three bundles; standing intake order")],
        "accessibility": [("UMBRELLA", "UI QA instrument with tested WCAG contrast (X-02)")],
        "workflow automation": [("UMBRELLA", "work engine with gates, scope and trails")],
        "structured explanation": [("CAPTAIN_MIND", "world.explain()/unknowns() (X-03)")],
        "child AI safety": [], "localization": [], "offline operation": [], "content lifecycle": [],
        "sensor simulation": [], "commerce": []}
    projects = sorted(f[:-5] for f in os.listdir(registry_dir) if f.endswith(".json"))
    return {"capabilities": {c: {"demonstratedBy": [{"project": p, "evidence": e} for p, e in v],
                                 "unknownFor": "every project whose artefact is not here"} for c, v in have.items()},
            "projects": projects}


if __name__ == "__main__":
    problems = check(EXPERIMENTS)
    out = os.path.join(ROOT, "docs", "portfolio")
    json.dump({"experiments": EXPERIMENTS, "problems": problems}, open(os.path.join(out, "EXPERIMENTS.json"), "w"), indent=1)
    json.dump(capability_graph(os.path.join(out, "registry")), open(os.path.join(out, "CAPABILITY-GRAPH.json"), "w"), indent=1)
    print(json.dumps({"experiments": {e["id"]: e["maturity"] for e in EXPERIMENTS}, "problems": problems}))
    sys.exit(1 if problems else 0)
