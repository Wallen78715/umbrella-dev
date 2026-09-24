# UMBRELLA — FAILURE MODEL

| failure | behaviour | test |
|---|---|---|
| MIND worker dies | adapter becomes UNAVAILABLE; reads return NOT_CONNECTED; no answer is produced | R08, M12 |
| MIND disconnected between challenge and confirmation | WHITEBOXX `could_have_occurred=False` → NOT_EXECUTED | R08b |
| MIND raises during a write | WHITEBOXX marks FAILED; MIND's reason reaches the Founder | H-ingest-refusal, M27 |
| WHITEBOXX down | reads and protected actions return NOT_CONNECTED; MIND is never called | R09, M17 |
| version or identity mismatch | INCOMPATIBLE at connect; worker stopped | R13, H-downgrade |
| corrupted or mis-attributed worker result | FAILED; nothing carried | H-forged-source, M24, M25 |
| expired confirmation | REFUSED, nonce consumed | H-stale, M16 |
| ledger tampered | UMBRELLA refuses to open it | H-evidence-deletion |
| UMBRELLA crash | frozen systems unaffected (separate processes, read-only use); WHITEBOXX sessions and challenges are lost with the worker and must be reopened (F-W8); a write interrupted between execution and ledger append is not reconciled by UMBRELLA today | test_zz (partial) |

**Isolation.** MIND and WHITEBOXX share no process, memory or store, so one failing cannot corrupt the other.
Reconnecting MIND leaves the WHITEBOXX session intact (R12).
**Open:** crash-between-execute-and-record reconciliation (WHITEBOXX's own `continuity` module models it) is not
bridged. Status: NOT_CONNECTED.
