# UMBRELLA — CAPABILITY REGISTRY

Status words: **PROVEN** = exercised by a passing test on the real frozen system. **BRIDGED** = routed and gated but
the named path is not exercised. Nothing is listed as connected that is not built.

| capability | system | kind | status |
|---|---|---|---|
| `mind.ask` | MIND | READ | PROVEN — answered, declined, UNKNOWN carried (R01, R05, R06) |
| `mind.report` | MIND | READ | PROVEN for all eight manifest kinds, including `knowledge-audit(scene_ref)` and `audience-lead(character_id, scene_ref)` with ids read from a connected surface (R01c); wrong or missing arguments are NOT_CAPABLE |
| `mind.register_source` | MIND | PROTECTED_WRITE | PROVEN success (UMBRELLA_ENFORCED) |
| `mind.anchor` | MIND | PROTECTED_WRITE | PROVEN: dangling evidence → UNKNOWN (R05b); overwrite refused by MIND, explicit supersede EXECUTED (H-anchor) |
| `mind.ingest` | MIND | PROTECTED_WRITE | PROVEN refusal (second screenplay) and PROVEN success into a fresh universe opened with `MindPlatform(root, id)`; the write is read back (P1A-ingest) |
| `mind.reveal_secret` | MIND | PROTECTED_WRITE | PROVEN refusal and PROVEN success — the success test learns the secret id from a labelled TEST ORACLE. For a Founder it stays **practically UNREACHABLE** (F-U15) |
| `whiteboxx.session` | WHITEBOXX | AUTHORITY | PROVEN (open, principal isolation, ended session) |
| `whiteboxx.read_gate` | WHITEBOXX | AUTHORITY | PROVEN |
| `whiteboxx.protected_gate` | WHITEBOXX | AUTHORITY | PROVEN (execute, refuse, replay, expiry, payload binding) |

## Not connected
| what | status | why |
|---|---|---|
| MIND workstation HTTP (42 routes), workstation project creation | NOT_CONNECTED | Platform API only; fresh universes come from `MindPlatform` directly |
| MIND `register_ingestor` | NOT_CONNECTED | mutates the process, no bridge need |
| MIND `validate_bridge_request/response` | NOT_CONNECTED | shaped for a Captain bridge (finding F-U12) |
| Hollywood Zero, model provider, Captain write | NOT_CONNECTED / NOT_CONFIGURED / FORBIDDEN | MIND's own state |
| WHITEBOXX BRAIN / CORTEX / COMMAND / COCKPIT | NOT_CONNECTED | Founder ruling: never presented as reasoning |
| WHITEBOXX First Signal UI (`product/ui_server.py`) | NOT_CONNECTED | not an authority service |
| SNAP / HOME hardware confirmation | EXTERNAL_DEPENDENCY | specified, not built |
| Captain Commander, Lion Beat, CyberKidz, HealthKidz, Lion Land, Hollywood Zero, HQ | NOT_CONNECTED | future plug-ins |
