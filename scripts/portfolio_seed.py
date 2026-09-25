#!/usr/bin/env python3
"""SEED THE PORTFOLIO REGISTRY from what exists (OBSERVED, by intake) and what the Founder stated (USER_STATED).
Writes docs/portfolio/registry/*.json, CONNECTION-MATRIX.json and PORTFOLIO-REPORT.md. Artefacts are only read."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from umbrella.portfolio.registry import (Registry, new_manifest, observe, intake_git_bundle, matrix_cell, fact)  # noqa
from umbrella import manifests as M  # noqa: E402

from umbrella import paths as _paths  # noqa: E402
MIND_BUNDLE = _paths.mind_bundle()
CAPTAIN_MIND_COMMIT = "3018537ed5e2cc9ae651870de77bd1a2ae88b798"
MISSING = "ARTIFACT_MISSING: no artefact for this project was supplied to this session"
UMB_TESTS = "tests/test_umbrella.py R01-R15 + tests/test_synergy.py + tests/test_journeys.py (clean room evidence)"


def seed(out_dir, wbx_bundle, mind_bundle=MIND_BUNDLE, reproduce_captain=True, reproduce_mind=False):
    regdir = os.path.join(out_dir, "registry")
    if os.path.isdir(regdir):                   # the registry is REBUILT from evidence: nothing stale survives (F-U81)
        for f in os.listdir(regdir):
            if f.endswith(".json"):
                os.remove(os.path.join(regdir, f))
    reg = Registry(regdir)
    builder = new_manifest("BUILDER_OPUS_55", "Builder agent: Claude Opus 5.5 (this session)", "AGENT", maturity="FUNCTIONAL")
    observe(builder, "maturity", "FUNCTIONAL", "authored every commit on the umbrella lines as 'umbrella-builder (Claude Opus 5.5)'")
    reg.save(builder)
    # ---------------------------------------------------------------- OBSERVED: artefacts that exist here
    mind = new_manifest("MIND", "MIND", "BRAIN", maturity="FROZEN")
    i = intake_git_bundle(mind_bundle, M.MIND_MANIFEST["candidateIdentity"]["commit"],
                          M.MIND_MANIFEST["candidateIdentity"]["bundleSha256"],
                          test_command="python3 -m unittest discover -s tests" if reproduce_mind else None)
    mind_repro = i.get("reproduction")
    observe(mind, "source", {k: i[k] for k in ("commit", "tree", "files", "tags", "sha256")}, "intake " + i["intakeDigest"][:16])
    observe(mind, "maturity", "FROZEN", "tag mind-realfilm-repair-01-candidate; 1361 tests reproduced (Phase 0)")
    observe(mind, "recovery", "MIND-MASTER.bundle + sha256 file", "sha256 matches the uploaded checksum file")
    mind["capabilities"] = ["reason", "analyze", "compare", "explain", "identify uncertainty (Platform API 1.3.0)"]
    mind["relationships"] = [{"type": "BRIDGES_TO", "target": "WHITEBOXX", "evidence": UMB_TESTS}]
    reg.save(mind)

    wbx = new_manifest("WHITEBOXX", "WHITEBOXX", "BRAIN", maturity="FROZEN")
    i = intake_git_bundle(wbx_bundle, M.WHITEBOXX_MANIFEST["candidateIdentity"]["commit"],
                          M.WHITEBOXX_MANIFEST["candidateIdentity"]["bundleSha256"])
    observe(wbx, "source", {k: i[k] for k in ("commit", "tree", "files", "tags", "sha256")}, "intake " + i["intakeDigest"][:16])
    observe(wbx, "maturity", "FROZEN", "WHITEBOXX canonical index: PRE-EXTERNAL-01 CURRENT; 65/67 batteries as shipped, "
                                       "67/67 with search-path fix (F-W1)")
    observe(wbx, "recovery", "review bundle inside WHITEBOXX-PRE-EXTERNAL-01-HANDOFF.zip (11/11 checksums)",
            "handoff CHECKSUMS.sha256 verified")
    wbx["capabilities"] = ["authorize (backbone)", "adjudicate claim provenance and currentness (kernel, re-qualified)"]
    wbx["relationships"] = [{"type": "BRIDGES_TO", "target": "MIND", "evidence": UMB_TESTS}]
    wbx["notes"] = ["two 'finals' exist: product-01-final a26eb16 (00_FINAL_FOUNDER_INDEX) and pre-external-01 "
                    "469293d; resolved by WHITEBOXX's own canonical index (PRE-EXTERNAL-01 CURRENT)",
                    "WHITEBOXX family packages in archives 2-3 (commercial, physical, cockpit, constellation, "
                    "three-brain stack, ...) are REGISTERED as lineage, not re-verified individually",
                    "canonical CURRENT items not present in this session: FULL-BUNDLE, START-BUNDLE, PART-1/2A/2B, "
                    "ALL-COMPRESSED"]
    reg.save(wbx)

    cm = new_manifest("CAPTAIN_MIND", "Captain Commander Intelligence (Captain Mind CM-04B)", "BRAIN", maturity="FUNCTIONAL")
    i = intake_git_bundle(mind_bundle, CAPTAIN_MIND_COMMIT,
                          test_command="python3 -m unittest discover -s tests" if reproduce_captain else None)
    observe(cm, "source", {k: i[k] for k in ("commit", "tree", "files", "sha256")},
            "intake " + i["intakeDigest"][:16] + " (Captain Commander base preserved inside the MIND bundle)")
    if reproduce_captain:
        observe(cm, "maturity", "FUNCTIONAL", "own battery reproduced: %s" % [r["tail"] for r in i["reproduction"]["runs"]])
    observe(cm, "recovery", "commit 3018537 inside MIND-MASTER.bundle", "clone of the bundle at that commit")
    cm["capabilities"] = ["identity kernel", "authority (EBRAHIM-only approvals)", "capability truth registry",
                          "memory core", "missions", "Commander Vault (VAULT layer NOT CONNECTED)",
                          "planning: LocalDeterministicPlanner (not an LLM)"]
    cm["blockers"] = ["CAPABILITY_GAP: VOICE and BODY layers NOT CONNECTED: Captain cannot yet communicate with people",
                      "DOCUMENTATION: in-tree CAPTAIN-MIND-CHECKPOINT.json is stale: it describes CM-01H (214 tests, "
                      "FROZEN), the commit is CM-04B (707 tests); 'FROZEN' is not established for CM-04B",
                      "UNKNOWN: later Captain Mind lineage, if any, is UNKNOWN in this session"]
    cm["relationships"] = [{"type": "BASE_OF", "target": "MIND", "evidence": "MIND-REPOSITORY-INDEPENDENCE.md; commit 3018537 is an ancestor of MIND 47f41a4"},
                           {"type": "REFERENCES", "target": "HOLLYWOOD_ZERO", "evidence": "CAPTAIN-MIND-EXECUTION-LEDGER.md (HZ boundary 648e632)"}]
    repro = {"CAPTAIN_MIND": i.get("reproduction"), "MIND": mind_repro}
    reg.save(cm)

    um = new_manifest("UMBRELLA", "Umbrella", "INFRASTRUCTURE", maturity="REVIEW_CANDIDATE")
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    observe(um, "source", {"commit": g("rev-parse", "umbrella-08-federation-candidate-1^{commit}"),
                           "tree": g("rev-parse", "umbrella-08-federation-candidate-1^{tree}"),
                           "tag": "umbrella-08-federation-candidate-1"}, "this repository's candidate tag")
    observe(um, "recovery", "umbrella-orchestrator.bundle (all refs)", "fresh-clone gate on every delivered bundle")
    observe(um, "maturity", "REVIEW_CANDIDATE", "tags umbrella-01..07; review kit for umbrella-06 verified")
    um["capabilities"] = ["bridge", "trust mesh", "two-brain synergy", "federation law", "portfolio registry"]
    um["relationships"] = [{"type": "BRIDGES_TO", "target": t, "evidence": UMB_TESTS} for t in ("MIND", "WHITEBOXX")] + \
                          [{"type": "CONNECTS_READ_ONLY", "target": "CAPTAIN_MIND", "evidence": "tests/test_captain.py C01-C04"}]
    reg.save(um)
    with open(os.path.join(out_dir, "reproductions.json"), "w") as f:     # OBSERVED test reproductions, by intake
        json.dump({k: v for k, v in repro.items() if v}, f, indent=1, sort_keys=True)
    # ---------------------------------------------------------------- USER_STATED: stated, not present
    stated = [("CAPTAIN_HQ", "Captain Commander HQ / Lion Empire HQ", "OPERATIONS", "PARTIAL",
               ["Founder-stated historical modules (unverified): Command Bridge, Recon, Forge, Library, Vault, "
                "Broadcast Studio, Agent Network, Mission Board, Product Pipeline, Design Forge, ApprovalGate, Activity "
                "Feed, Empire Mode, N8NHealthTile, ReadinessPanel, HealthCheckPanel, ProductFactoryPlus, CopyPackBuilder, "
                "CommanderConsole"]),
              ("CYBERKIDZ", "CyberKidz", "PRODUCT", "FROZEN", []), ("HEALTHKIDZ", "HealthKidz", "PRODUCT", "PARTIAL", []),
              ("LION_BEAT", "Lion Beat", "PRODUCT", "REVIEW_CANDIDATE", ["Founder states Candidate 4"]),
              ("LION_LAND", "Lion Land", "PRODUCT", "PARTIAL", []),
              ("CC_UNIVERSE", "Captain Commander Universe / World", "PRODUCT", "PARTIAL", []),
              ("HOLLYWOOD_ZERO", "Hollywood Zero", "PRODUCT", "EXPERIMENTAL",
               ["identity known BY REFERENCE only: source 648e632, checkpoint eba9b11, tag hz-zero-x-sprint-01 "
                "(recorded in MIND's and Captain Mind's ledgers)"]),
              ("CINEMATIC_MIND", "Cinematic Mind", "PRODUCT", "PARTIAL", []),
              ("CC_TELEVISION", "Captain Commander television / trilogy", "PRODUCT", "PARTIAL", []),
              ("CYBERSENIOR", "CyberSenior", "PRODUCT", "PARTIAL", []),
              ("HEARTAID", "HeartAid", "PRODUCT", "PARTIAL", ["stricter truth and authority ceilings required (§073)"]),
              ("MEDICAL_MERCY", "Medical Mercy", "PRODUCT", "PARTIAL", []),
              ("WATERCUBZ", "Watercubz", "PRODUCT", "PARTIAL", []),
              ("BRIGHTLIGHT_HQ", "Brightlight HQ", "OPERATIONS", "PARTIAL", []),
              ("COMMERCE", "Commerce / Etsy workflows", "EXTERNAL_ADAPTER", "PARTIAL", []),
              ("N8N", "n8n workflow automation", "EXTERNAL_ADAPTER", "PARTIAL", []),
              ("LION_EMPIRE_CORE", "Lion Empire Core", "OPERATIONS", "FROZEN",
               ["REPORTED from another chat (2026-09-25): CLOSED / RECOVERABLE / HANDOFF READY; contains Commander Vault V1.2 "
                "@577b9c2 and Captain HQ Ops v1.0.1 @abbf457; Captain Mind excluded; Etsy/Printify/n8n NOT_CONNECTED; "
                "independent review not performed -- none of this verified here"]),
              ("COMMANDER_VAULT", "Commander Vault", "COMPONENT", "FROZEN", ["REPORTED: V1.2 @577b9c2 inside Lion Empire Core"]),
              ("CAPTAIN_HQ_OPS", "Captain HQ Ops", "OPERATIONS", "FROZEN", ["REPORTED: v1.0.1 @abbf457 inside Lion Empire Core"])]
    for pid, name, cls, maturity, notes in stated:
        m = new_manifest(pid, name, cls, maturity=maturity, notes=[MISSING] + notes)
        m["blockers"] = [MISSING]
        if pid == "CINEMATIC_MIND":
            m["relationships"] = [{"type": "REFERENCED_BY", "target": "MIND", "evidence": "MIND specs/FORGE-MIND-X-DIRECTIVE.md "
                                   "(verbatim extract of HZ_CINEMATIC_MIND_SUPER_MEGA_FORGE_PROMPT.docx)"}]
            m["class"] = "BRAIN"
            m["notes"].append("Founder classification R-03-005 (USER_STATED): a separate specialized cinematic/creative intelligence "
                              "for Hollywood Zero; distinct from MIND and WHITEBOXX; not an authority root; not canon authority; "
                              "not merged into Hollywood Zero; READ_ONLY / ARTIFACT_VERIFICATION_REQUIRED")
        if pid == "CAPTAIN_HQ":
            m["notes"].append("discovery (docs/portfolio/discovery.json): 6 modules PARTIAL (in Captain Mind or by "
                              "reference), 15 MISSING from every artefact supplied; state RECOVERY_REQUIRED")
        if pid == "HOLLYWOOD_ZERO":
            m["relationships"] = [{"type": "REFERENCED_BY", "target": "CAPTAIN_MIND",
                                   "evidence": "CAPTAIN-MIND-EXECUTION-LEDGER.md (HZ boundary 648e632)"}]
        reg.save(m)
    # the lions, RECOVERED from Captain Mind's code (Order 02 §032) -- MODELED, not running
    import portfolio_discovery as PD
    found, where = PD.lions(mind_bundle)
    for side, key in (("HQ", "HQ_LIONS"), ("HZ", "HZ_LIONS")):
        for name in found[key]["names"]:
            pid = "%s_LION_%s" % (side, name.replace("_LION", ""))
            lion = new_manifest(pid, name, "AGENT", maturity="MODELED")
            observe(lion, "maturity", "MODELED", "%s line %d (%s)" % (where, found[key]["line"], key))
            lion["blockers"] = ["CAPABILITY_GAP: no runtime agent -- modelled in Captain Mind only"] + \
                (["UNKNOWN: canonical role awaits the Lion Empire / Captain HQ artefacts (R-03-004)"] if side == "HQ" else []) + \
                (["EXTERNAL: Hollywood Zero NOT CONNECTED -- modeled role only, no production execution"] if side == "HZ" else [])
            lion["notes"] = ["authority RECOMMEND_ONLY: a specialist may recommend; Captain synthesizes; Ebrahim remains "
                             "final authority"] + (["as the Founder's canonical AI-lion role: ROLE_CANON_REQUIRED (ruling "
                                                    "R-03-004) until verified against the real Lion Empire / Captain HQ "
                                                    "artefacts; Captain Mind's code is a candidate source, not the canon"]
                                                   if side == "HQ" else [])
            reg.save(lion)
    ccb = new_manifest("CAPTAIN_COMMAND_BRIDGE", "Captain Command Bridge (client half, Captain <-> Hollywood Zero)",
                       "COMPONENT", maturity="ARTIFACT_MISSING")
    observe(ccb, "maturity", "ARTIFACT_MISSING", "searched: " + PD.SEARCHED)
    ccb["blockers"] = ["ARTIFACT_MISSING: repo captain-command-bridge (SOURCE e165349, CHECKPOINT d4f24c3) not supplied"]
    ccb["notes"] = ["known BY REFERENCE from CAPTAIN-MIND-EXECUTION-LEDGER.md CM-02A, which records 57/57 tests and "
                    "24/24 mutants (claims, not reproduced here)"]
    reg.save(ccb)
    # ---------------------------------------------------------------- connection matrix (Order 02 §080), derived
    proven = "tests/test_umbrella.py R01-R15 + tests/test_synergy.py + tests/test_journeys.py (clean room evidence)"
    x03 = "tests/test_captain.py c05-c07 (lab X-03: real Captain explains in a throwaway instance)"
    cols = ("MIND", "WHITEBOXX", "CAPTAIN", "HQ", "UMBRELLA")
    known = {
        ("MIND", "WHITEBOXX"): ("CONNECTED", proven), ("WHITEBOXX", "MIND"): ("CONNECTED", proven),
        ("MIND", "UMBRELLA"): ("CONNECTED", proven), ("WHITEBOXX", "UMBRELLA"): ("CONNECTED", proven),
        ("UMBRELLA", "MIND"): ("CONNECTED", proven), ("UMBRELLA", "WHITEBOXX"): ("CONNECTED", proven),
        ("MIND", "CAPTAIN"): ("EXPERIMENTAL", x03), ("CAPTAIN_MIND", "MIND"): ("EXPERIMENTAL", x03),
        ("WHITEBOXX", "CAPTAIN"): ("EXPERIMENTAL", x03), ("CAPTAIN_MIND", "WHITEBOXX"): ("EXPERIMENTAL", x03),
        ("CAPTAIN_MIND", "UMBRELLA"): ("READ_ONLY", "tests/test_captain.py c01-c04 (status() only)"),
        ("UMBRELLA", "CAPTAIN"): ("READ_ONLY", "tests/test_captain.py c01-c04 (status() only)")}
    self_col = {"MIND": "MIND", "WHITEBOXX": "WHITEBOXX", "CAPTAIN_MIND": "CAPTAIN", "CAPTAIN_HQ": "HQ", "UMBRELLA": "UMBRELLA"}
    matrix = {}
    for m in reg.all():
        if m["class"] in ("AGENT",):
            continue
        pid, row = m["projectId"], {}
        missing = any(b.startswith("ARTIFACT_MISSING") for b in m["blockers"])
        for c in cols:
            if self_col.get(pid) == c:
                row[c] = matrix_cell("NOT_NEEDED")
            elif (pid, c) in known:
                row[c] = matrix_cell(*known[(pid, c)])
            elif missing or c == "HQ":
                row[c] = matrix_cell("ARTIFACT_REQUIRED")   # its own artefact, or HQ's, is not here
            else:
                row[c] = matrix_cell("CONTRACT_READY")      # a contract exists; no contact has been proven
        matrix[pid] = row
    with open(os.path.join(out_dir, "CONNECTION-MATRIX.json"), "w") as f:
        json.dump(matrix, f, indent=1, sort_keys=True)
    return reg, matrix


def report(reg, matrix, out_dir):
    ms = reg.all()
    present = [m for m in ms if m["source"]["class"] == "OBSERVED"]
    missing = [m for m in ms if any(b.startswith("ARTIFACT_MISSING") for b in m["blockers"])]
    lions = [m for m in ms if m["class"] == "AGENT"]
    L = ["# PORTFOLIO — WHERE WE STAND", "",
         "**What we own (registered):** %d projects and agents. **Present here and verified:** %s. "
         "**Known but not supplied:** %d." % (len(ms), ", ".join(m["name"] for m in present), len(missing)), "",
         "**Working, reproduced here:** MIND (1361 tests), WHITEBOXX (67 batteries), Captain Mind (707 tests ×3), "
         "Umbrella (gate, mutation and reachability in a clean room).", "",
         "**Connected, with proof:** MIND ↔ WHITEBOXX only. Everything else is NOT_CONNECTED, CONTRACT_READY or BLOCKED.", "",
         "**Waiting on you:**",
         "1. Upload the frozen artefacts you want onboarded next (Lion Beat Candidate 4 first, per §109).",
         "2. Confirm or supply the eight AI lions' roles (%d registered as ROLE_CANON_REQUIRED)." % len(lions),
         "3. Decide the open rule conflict: may MIND answer reads while WHITEBOXX is down?",
         "4. Decide whether the review kit should move from umbrella-06 to umbrella-07.", "",
         "**Blocked externally:** %s." % ", ".join(m["name"] for m in missing), "",
         "**What we can NOT truthfully claim:** that any product other than MIND is connected; that Captain can talk "
         "to people (its VOICE layer is NOT CONNECTED); that anything is independently reviewed; that Founder-stated "
         "statuses (e.g. CyberKidz FROZEN) are verified — they are USER_STATED until their artefacts arrive."]
    with open(os.path.join(out_dir, "PORTFOLIO-REPORT.md"), "w") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    out = os.path.join(ROOT, "docs", "portfolio")
    reg, matrix = seed(out, sys.argv[1], reproduce_mind=True)
    report(reg, matrix, out)
    print(json.dumps({m["projectId"]: [m["maturity"]["value"], m["maturity"]["class"], m["source"]["class"]]
                      for m in reg.all()}))
