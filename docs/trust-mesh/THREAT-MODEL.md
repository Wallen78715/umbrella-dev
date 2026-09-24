# TRUST MESH — THREAT MODEL (discovery draft)

**Assets.** Founder authority · MIND store and truth classes · WHITEBOXX authority decisions · session capability
secrets · the evidence ledger · future product data (child-related and health data above all) · frozen identities.

**Adversaries assumed.** A buggy or lying product node · a caller with a leaked session id or captured proof · a
compromised or defective Edge · a stale or unavailable policy source · an unreliable clock · a builder mistake
(the most frequently observed adversary so far: F-U2–F-U6, F-U16, F-U18–F-U20).

| threat | today | evidence | mesh work |
|---|---|---|---|
| forged Founder approval | Ed25519 over adapter-held challenge | R02, M01 | carry into every Edge |
| replayed approval / capability | nonce + messageId consumption at the boundary | R07, FU7, M15, M31 | add usage counts |
| stolen session id | request-bound capability proof | FU7, M29 | per-route capabilities |
| payload / target swap after approval | digest binding in WHITEBOXX manifest check | H-payload-swap, M19, M28 | same, per Edge |
| confused deputy (UMBRELLA writes for a caller) | single gateway, grants minted only in `execute()` | FU8, M34, M35 | one gateway per product |
| MIND output used as authority | role check | R03, M13 | route contracts name authority sources |
| WHITEBOXX cognition posing as reasoning | NOT_CONNECTED + role check | R04, M14 | unchanged |
| UNKNOWN upgraded in transit | verbatim carriage + digest | R05, M03 | envelope v2 keeps it verbatim |
| provenance stripped or swapped | provenance built from worker results | R10, M05, M25 | per-hop provenance |
| evidence deletion | hash chain, fail closed | R15, M06 | external anchoring: OPEN |
| degraded mode granting permission | NOT_CONNECTED / NOT_EXECUTED, never success | R08, R09, M12, M17 | policy-cache rules |
| version downgrade | exact pins, INCOMPATIBLE | R13, M18 | per-component versions |
| cross-workspace / cross-principal leakage | WHITEBOXX checks + capability binding | R11, M11, M38 | per-route workspace rules |
| cross-product leakage | no second product exists | — | **untestable until Phase C/D** |
| compromised Edge blast radius | no Edges exist | — | **design only** |
| central superuser by accident | Founder role signs, no stored bearer token | FU7 | review each new capability |
| observability leaking content | ledger stores digests, not secrets | FU7 secret test | classification-aware telemetry |
| code inside UMBRELLA's process bypassing the gateway | not preventable in-process; source scan proves no module does it | FU8 scan | stated ceiling |

**Stated ceilings.** Founder confirmation proves key possession, not presence · UMBRELLA_ENFORCED is not
destination-verified authorization · the ledger detects tampering but is not anchored off-machine · everything is
builder-tested.
