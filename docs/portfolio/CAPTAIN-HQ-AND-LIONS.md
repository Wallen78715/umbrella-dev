# CAPTAIN HQ, AI LIONS AND CAPTAIN — DISCOVERY (derived from docs/portfolio/discovery.json)

Searched: MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3.

## Captain HQ / Lion Empire HQ — RECOVERY_REQUIRED

| module | state | evidence |
|---|---|---|
| Command Bridge | PARTIAL | Captain Command Bridge (client half, Captain<->Hollywood Zero, contract CCB/1) known BY REFERENCE: repo captain-command-bridge, SOURCE e165349 / CHECKPOINT d4f24c3, 57/57 tests, 24/24 mutants (CAPTAIN-MIND-EXECUTION-LEDGER.md CM-02A); artefact not supplied; whether it is HQ's Command Bridge is UNKNOWN |
| Agent Network | PARTIAL | specialist registry and bounded delegation modelled in captain_mind/capability_engine.py @ 3018537; no runtime agents |
| Mission Board | PARTIAL | mission engine in captain_mind/mission.py @3018537; no board or UI found |
| Vault | PARTIAL | Commander Vault modules vault_command/vault_rooms/vault_surfaces @3018537; Captain's own truth: CAPTAIN_VAULT NOT CONNECTED |
| ApprovalGate | PARTIAL | EBRAHIM-only approvals in captain_mind/authority.py and contract.py @3018537; no HQ ApprovalGate component found |
| ReadinessPanel | PARTIAL | a readiness ENGINE in Captain Mind (CM-02B); no panel found |
| Recon | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Forge | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3); MIND's FORGE-MIND-X is a Hollywood Zero programme (specs/FORGE-MIND-X-DIRECTIVE.md), not HQ's Forge |
| Library | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Broadcast Studio | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Product Pipeline | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Design Forge | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Activity Feed | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| Empire Mode | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| N8NHealthTile | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| HealthCheckPanel | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| ProductFactoryPlus | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| CopyPackBuilder | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| CommanderConsole | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| n8n integration | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |
| commerce / Etsy workflow | MISSING | not found in any artefact supplied (MIND bundle: all 123 refs / 284 commits (file names in all history, contents at every ref tip); WHITEBOXX-1/2/3-AV-3.zip: every text file, nested archives to depth 3) |

## HQ lions — MODELED (names and authority rules recovered from code; no runtime agent)

STRATEGY_LION, PRODUCT_LION, EDUCATION_LION, HEALTH_LION, SAFETY_LION, STORY_LION, OPERATIONS_LION, RESEARCH_LION

Authority: RECOMMEND_ONLY — "a specialist may recommend; Captain synthesizes; Ebrahim remains final authority". a spawned worker cannot hold more authority than its specialist. Evidence: captain_mind/capability_engine.py @ 3018537 lines 353-395 (register_specialist, spawn_worker).

## HZ lions — MODELED; Hollywood Zero NOT CONNECTED -- modeled role only, no production execution

SCRIPT_LION, PREVIS_LION, RENDER_LION, SOUND_LION, EDIT_LION, VFX_LION, PIPELINE_LION, RELEASE_LION

Authority: RECOMMEND_ONLY — "a specialist may recommend; Captain synthesizes; Ebrahim remains final authority". a spawned worker cannot hold more authority than its specialist. Evidence: captain_mind/capability_engine.py @ 3018537 lines 353-395 (register_specialist, spawn_worker).

Mapping the HQ lions to the Founder's eight AI lions is DERIVED (same count, HQ side) and needs the Founder's confirmation.

## Captain

- exposes: CaptainMind.status() -- connected read-only through Umbrella
- command pipeline: EBRAHIM-only commands with replay protection; NOT connected by Umbrella
- communication with people: NOT_CONNECTED by Captain's own truth (CAPTAIN_VOICE, captain_voice)
- explanation capability: EXISTS_UNWIRED — captain_mind/world.py explain(cid) and unknowns() @3018537. Blocker: it explains only claims inside Captain's world model; add_claim/add_evidence WRITE Captain's state (world.json, audit) -- beyond the read-only onboarding stage (§025). Next: lab experiment X-03 on a DISPOSABLE Captain instance; no persistent Captain state touched.
- missing: voice, body, vault connection, later lineage after CM-04B (UNKNOWN)
