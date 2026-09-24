# UMBRELLA — CAPABILITY REGISTRY

Status words: **PROVEN** = exercised by a passing test on the real frozen system. **BRIDGED** = routed and gated but
the named path is not exercised. Nothing is listed as connected that is not built.

| capability | system | kind | status |
|---|---|---|---|
| `mind.ask` | MIND | READ | PROVEN — answered, declined, UNKNOWN carried (R01, R05, R06) |
| `mind.report` | MIND | READ | PROVEN for all six manifest kinds (R01c); kinds needing arguments (`audience-lead`, `knowledge-audit`) NOT_CONNECTED |
| `mind.register_source` | MIND | PROTECTED_WRITE | PROVEN — executed once through the full gate (H-status, R07) |
| `mind.anchor` | MIND | PROTECTED_WRITE | PROVEN: dangling evidence → UNKNOWN (R05b); overwrite refused by MIND, explicit supersede EXECUTED (H-anchor) |
| `mind.ingest` | MIND | PROTECTED_WRITE | PROVEN on the refusal path (MIND refuses a second screenplay); success path BRIDGED — needs an empty project, which UMBRELLA cannot create (project creation NOT_CONNECTED) |
| `mind.reveal_secret` | MIND | PROTECTED_WRITE | Gate → MIND path PROVEN on refusal (H-reveal). **Practically UNREACHABLE**: no connected read surface exposes a secret id (F-U15) |
| `whiteboxx.session` | WHITEBOXX | AUTHORITY | PROVEN (open, principal isolation, ended session) |
| `whiteboxx.read_gate` | WHITEBOXX | AUTHORITY | PROVEN |
| `whiteboxx.protected_gate` | WHITEBOXX | AUTHORITY | PROVEN (execute, refuse, replay, expiry, payload binding) |

## Not connected
| what | status | why |
|---|---|---|
| MIND workstation HTTP (42 routes), project creation | NOT_CONNECTED | Platform API only |
| MIND `register_ingestor` | NOT_CONNECTED | mutates the process, no bridge need |
| MIND `validate_bridge_request/response` | NOT_CONNECTED | shaped for a Captain bridge (finding F-U12) |
| Hollywood Zero, model provider, Captain write | NOT_CONNECTED / NOT_CONFIGURED / FORBIDDEN | MIND's own state |
| WHITEBOXX BRAIN / CORTEX / COMMAND / COCKPIT | NOT_CONNECTED | Founder ruling: never presented as reasoning |
| WHITEBOXX First Signal UI (`product/ui_server.py`) | NOT_CONNECTED | not an authority service |
| SNAP / HOME hardware confirmation | EXTERNAL_DEPENDENCY | specified, not built |
| Captain Commander, Lion Beat, CyberKidz, HealthKidz, Lion Land, Hollywood Zero, HQ | NOT_CONNECTED | future plug-ins |
