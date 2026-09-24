# UMBRELLA — EVIDENCE MODEL

`umbrella/ledger.py`. One JSON event per line, fsynced. Each event: `seq`, `prev` (hash of the previous event),
`at`, `type`, `correlationId`, `principal`, `system`, `candidate`, `detail`, `hash` (sha256 of the rest).

Event types: MESSAGE_ACCEPTED, MESSAGE_REJECTED, SESSION_CHALLENGE_ISSUED, SESSION_OPENED, SESSION_REFUSED,
READ_REFUSED, REASONING_RESULT, PROTECTED_CHALLENGE_ISSUED, PROTECTED_REFUSED, PROTECTED_RESULT, SYSTEM_CONNECTED,
SYSTEM_DISCONNECTED, SYSTEM_REFUSED_CONNECTION, SYSTEM_UNAVAILABLE, HEALTH.

Questions answerable from the ledger: what happened (type), who requested it (principal), which system acted and at
which candidate (system, candidate), which authority applied (WHITEBOXX decision in detail), what came back (result
digests and outcome), what failed or was refused (with reasons), and the full action payload for every protected
challenge.

**Tamper behaviour:** a deleted, reordered or edited event breaks the chain; opening such a ledger raises
`LedgerCorrupt` and UMBRELLA refuses to continue (H-evidence-deletion, M06).
**Limit:** the chain detects tampering; it does not prevent someone with file access from deleting the whole file.
It is not anchored outside the machine.
