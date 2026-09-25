#!/usr/bin/env python3
"""HQ / AI-LION / CAPTAIN DISCOVERY (Order 02 §027-§032), from artefacts only. Every classification carries the
evidence it rests on; MISSING means "not found in any artefact supplied to this session", never "never existed".
Writes docs/portfolio/discovery.json; the Markdown views are derived from it."""
import ast, json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella import paths as _paths  # noqa: E402
MIND_BUNDLE = _paths.mind_bundle()
CAPTAIN = "3018537ed5e2cc9ae651870de77bd1a2ae88b798"
SEARCHED = ("MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); "
            "WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3")


def lions(bundle=MIND_BUNDLE):
    work = tempfile.mkdtemp(prefix="lions-")
    try:
        subprocess.run(["git", "clone", "-q", "--mirror", bundle, work + "/m.git"], check=True, capture_output=True)
        src = subprocess.run(["git", "--git-dir", work + "/m.git", "show", CAPTAIN + ":captain_mind/capability_engine.py"],
                             capture_output=True, text=True, check=True).stdout
    finally:
        shutil.rmtree(work, ignore_errors=True)       # F-U89
    found = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("HQ_LIONS", "HZ_LIONS"):
            found[node.targets[0].id] = {"names": list(ast.literal_eval(node.value)), "line": node.lineno}
    return found, "captain_mind/capability_engine.py @ %s" % CAPTAIN[:7]


def discovery():
    L, where = lions()
    lion_rule = {"authority": "RECOMMEND_ONLY", "authorityNote": "a specialist may recommend; Captain synthesizes; "
                 "Ebrahim remains final authority", "delegation": "a spawned worker cannot hold more authority than "
                 "its specialist", "evidence": where + " lines 353-395 (register_specialist, spawn_worker)"}
    E = lambda s: {"state": s[0], "evidence": s[1]}
    hq = {
        "Command Bridge": E(("PARTIAL", "Captain Command Bridge (client half, Captain<->Hollywood Zero, contract CCB/1) known BY "
                            "REFERENCE: repo captain-command-bridge, SOURCE e165349 / CHECKPOINT d4f24c3, 57/57 tests, "
                            "24/24 mutants (CAPTAIN-MIND-EXECUTION-LEDGER.md CM-02A); artefact not supplied; whether "
                            "it is HQ's Command Bridge is UNKNOWN")),
        "Agent Network": E(("PARTIAL", "specialist registry and bounded delegation modelled in " + where + "; no runtime agents")),
        "Mission Board": E(("PARTIAL", "mission engine in captain_mind/mission.py @3018537; no board or UI found")),
        "Vault": E(("PARTIAL", "Commander Vault modules vault_command/vault_rooms/vault_surfaces @3018537; Captain's own "
                           "truth: CAPTAIN_VAULT NOT CONNECTED")),
        "ApprovalGate": E(("PARTIAL", "EBRAHIM-only approvals in captain_mind/authority.py and contract.py @3018537; no HQ "
                                  "ApprovalGate component found")),
        "ReadinessPanel": E(("PARTIAL", "a readiness ENGINE in Captain Mind (CM-02B); no panel found")),
    }
    for m in ("Recon", "Forge", "Library", "Broadcast Studio", "Product Pipeline", "Design Forge", "Activity Feed",
              "Empire Mode", "N8NHealthTile", "HealthCheckPanel", "ProductFactoryPlus", "CopyPackBuilder",
              "CommanderConsole", "n8n integration", "commerce / Etsy workflow"):
        hq[m] = E(("MISSING", "not found in any artefact supplied (%s)" % SEARCHED))
    hq["Forge"]["note"] = "MIND's FORGE-MIND-X is a Hollywood Zero programme (specs/FORGE-MIND-X-DIRECTIVE.md), not HQ's Forge"
    return {
        "searched": SEARCHED,
        "captainHQ": {"state": "RECOVERY_REQUIRED", "modules": hq,
                      "otherTraces": ["'Lion Empire' appears only as a label in WHITEBOXX-2-AV-3/whiteboxx-founder-cockpit.html"]},
        "lions": {"HQ": {"names": L["HQ_LIONS"]["names"], "evidence": "%s line %d" % (where, L["HQ_LIONS"]["line"]),
                         "status": "MODELED (names and authority rules recovered from code; no runtime agent)",
                         "mappingToFoundersEightAILions": {"class": "DERIVED", "basis": "same count, HQ side",
                                                            "needs": "Founder confirmation"}, **lion_rule},
                  "HZ": {"names": L["HZ_LIONS"]["names"], "evidence": "%s line %d" % (where, L["HZ_LIONS"]["line"]),
                         "status": "MODELED; Hollywood Zero NOT CONNECTED -- modeled role only, no production execution",
                         **lion_rule}},
        "captain": {"exposes": ["CaptainMind.status() -- connected read-only through Umbrella"],
                    "commandPipeline": "EBRAHIM-only commands with replay protection; NOT connected by Umbrella",
                    "communicationWithPeople": "NOT_CONNECTED by Captain's own truth (CAPTAIN_VOICE, captain_voice)",
                    "explanationCapability": {"state": "EXISTS_UNWIRED",
                        "evidence": "captain_mind/world.py explain(cid) and unknowns() @3018537",
                        "blocker": "it explains only claims inside Captain's world model; add_claim/add_evidence WRITE "
                                   "Captain's state (world.json, audit) -- beyond the read-only onboarding stage (§025)",
                        "nextStep": "lab experiment X-03 on a DISPOSABLE Captain instance; no persistent Captain state touched"},
                    "missing": ["voice", "body", "vault connection", "later lineage after CM-04B (UNKNOWN)"]},
        "commandBridgeRepo": {"state": "KNOWN_PROJECT / ARTIFACT_REQUIRED", "identity": "SOURCE e165349, CHECKPOINT d4f24c3",
                              "evidence": "CAPTAIN-MIND-EXECUTION-LEDGER.md (CM-02A)"},
        "cinematicMind": {"state": "AMBIGUOUS", "evidence": "MIND carries specs/FORGE-MIND-X-DIRECTIVE.md, a verbatim extract "
                          "of HZ_CINEMATIC_MIND_SUPER_MEGA_FORGE_PROMPT.docx (sha256 3fd4b536...)",
                          "question": "is Cinematic Mind MIND itself, a MIND programme, or a separate system?"}}


def markdown(d):
    L = ["# CAPTAIN HQ, AI LIONS AND CAPTAIN — DISCOVERY (derived from docs/portfolio/discovery.json)", "",
         "Searched: " + d["searched"] + ".", "", "## Captain HQ / Lion Empire HQ — %s" % d["captainHQ"]["state"], "",
         "| module | state | evidence |", "|---|---|---|"]
    L += ["| %s | %s | %s |" % (k, v["state"], v["evidence"] + ("; " + v["note"] if v.get("note") else ""))
          for k, v in d["captainHQ"]["modules"].items()]
    for side in ("HQ", "HZ"):
        x = d["lions"][side]
        L += ["", "## %s lions — %s" % (side, x["status"]), "", ", ".join(x["names"]), "",
              "Authority: %s — \"%s\". %s. Evidence: %s." % (x["authority"], x["authorityNote"], x["delegation"], x["evidence"])]
    L += ["", "Mapping the HQ lions to the Founder's eight AI lions is DERIVED (same count, HQ side) and needs the Founder's "
          "confirmation.", "", "## Captain", ""]
    c = d["captain"]
    L += ["- exposes: %s" % "; ".join(c["exposes"]), "- command pipeline: " + c["commandPipeline"],
          "- communication with people: " + c["communicationWithPeople"],
          "- explanation capability: %s — %s. Blocker: %s. Next: %s." % (c["explanationCapability"]["state"],
              c["explanationCapability"]["evidence"], c["explanationCapability"]["blocker"], c["explanationCapability"]["nextStep"]),
          "- missing: " + ", ".join(c["missing"])]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    d = discovery()
    json.dump(d, open(os.path.join(ROOT, "docs", "portfolio", "discovery.json"), "w"), indent=1)
    open(os.path.join(ROOT, "docs", "portfolio", "CAPTAIN-HQ-AND-LIONS.md"), "w").write(markdown(d))
    print(json.dumps({"HQ": d["captainHQ"]["state"], "partial": sum(v["state"] == "PARTIAL" for v in d["captainHQ"]["modules"].values()),
                      "missing": sum(v["state"] == "MISSING" for v in d["captainHQ"]["modules"].values()),
                      "HQ_lions": d["lions"]["HQ"]["names"], "HZ_lions": d["lions"]["HZ"]["names"]}))
