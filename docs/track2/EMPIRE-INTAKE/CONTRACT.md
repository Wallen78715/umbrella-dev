# TRACK 2 → EMPIRE — ARCHITECTURE AND COMPATIBILITY CONTRACT (§105–§108)

Builder-tested only. Not independently reviewed. The Empire builder decides what to adopt (§106); nothing here is
merged into the Empire repository (§109).

## What Track 2 delivers
A **standalone sovereign federation kernel** (`umbrella/core/`). Decision (queue item 4): it is **not** wired under
the original orchestrator's live routes — that orchestrator is Candidate 1, the unchanged review specimen. The kernel
reaches the real MIND, WHITEBOXX and Captain read-only through `triad.py`, which uses the adapters Candidate 1 proved.

## Minimum protocol
Envelope **v2.0** (floor 2.0; versions compare as numbers; no downgrade). Every field is required, nothing extra:
`requestId traceId correlationId parentRequest sourceSystem targetSystem sourceInstance targetCapability principal
purpose protocolVersion schemaVersion capabilityVersion createdAt expiresAt freshnessCeiling nonce replayToken
authorityCeiling truthSemantics(=PRESERVE) provenance sensitivity expectedResponse timeoutMs cancellation
idempotencyKey payload`. Named refusals include UNKNOWN_FIELD, MISSING_FIELD, BAD_TYPE, UNSUPPORTED_PROTOCOL,
FUTURE_TIMESTAMP, EXPIRED, STALE, REPLAY_NONCE, DUPLICATE_REQUEST_ID. Across processes an envelope travels in a
signed wrapper `{envelope, signer, signature}`: registered keys only, and the signer must be the envelope's source.

## Response and truth states
`RESULT UNKNOWN REFUSED UNAVAILABLE PARTIAL TIMEOUT_OUTCOME_UNKNOWN CONFLICT ABSTAINED`. A non-RESULT carries no
answer; a refusal carries a reason. ORCHESTRA concludes only `UNABLE_TO_ESTABLISH CONFLICT CONTRIBUTIONS_ONLY
NO_CONTRIBUTIONS` and names `VERIFICATION_/REASONING_/DOMAIN_STATE_UNAVAILABLE`; agreement is metadata, never truth.

## Authority semantics
Grants are exact `(principal, action, target, capability, purpose)`; actions `ask answer advise verify mutate
authorize execute`; nothing is inferred from context; never transitive; only a human may `authorize`. Policy compiles
from `docs/track2/POLICY.json`; a policy beyond a role's ceiling is rejected whole. Requests above a peer's declared
sensitivity are refused.

## Mission, trace, evidence and recovery APIs
Missions: validated before running; step states AUTHORIZED → STARTED → SUCCEEDED/ACTION_EXECUTED | REFUSED | FAILED |
OUTCOME_UNKNOWN; PARTIALLY_COMPLETED is never FAILED; one idempotency key per step, never two live calls with one key.
Trace entries: `requestId traceId parent from to capability state reason purpose principal servedBy`. Evidence
objects carry scope and freshness (CURRENT TIMELESS EXPIRED HISTORICAL UNKNOWN); consequential chains end in a human
decision. Snapshots are sealed and historical; restore connects nothing, authorizes nothing and forgets nothing.

## Migration (§108)
Track 1 at `track1-empire-01-candidate-19` (inspected read-only on 2026-09-26) has no kernel modules of these names
and shares no history with this line: adoption is additive — vendor `umbrella/core` (plus `integrity/stability.py`,
`founder_keys.py`) pinned to the candidate commit, and bring the owning batteries with it.

## Limitations and security notes
Reference peers are simulations. Only MIND ↔ WHITEBOXX is a proven real connection; Captain is status-only. The
production Founder key is NOT_CONFIGURED (a DEV/INTEGRATION public key speaks only in integration mode). Performance
figures come from one developer machine. The one-writer lock is session-bound; a run that copies the marker could
pass, so collisions are made loud, not impossible. Replay protection is per kernel instance (durable per log file).
