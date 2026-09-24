# FEDERATION CONTRACT (schema 1.0.0)

**Envelope** (`umbrella/federation/envelope.py`): schemaVersion · messageId · caller · target · purpose ·
requestType · timestamp · freshnessWindow · provenance · truthState · authorityCeiling · correlationId · nonce ·
responseTo · capabilityVersion · body · failureSemantics · integrity. Strict: nothing more, nothing less.
Signed by the sender's own Ed25519 key; a caller ID in JSON is only a claim. Refused as MALFORMED, VERSION_MISMATCH
(other major), FAILED_INTEGRITY, UNAUTHORIZED (wrong target or a truth state beyond the sender's role),
QUARANTINED_FUTURE, STALE, REPLAY. Nonces are consumed per recipient on disk: replay protection survives restarts.

**Truth law** (`truth.py`): two axes that never mix — CLAIM states (what content is) and VERIFICATION states (what
WHITEBOXX found about its provenance, integrity and currentness). A verification is an attachment; it never rewrites
a claim. `derive()` never exceeds the weakest input or the transformation's ceiling, never produces an authority
state, and normalises any absent input to UNKNOWN.

**Decisions** (`decision.py`): only a Founder-signed object decides; it is scoped, expiring and single-use.
Decision ≠ execution: PROPOSED → AUTHORIZED → EXECUTION_REQUESTED → EXECUTED → VERIFIED_SUCCESS | FAILED | UNKNOWN.

**Communicator** (`communicator.py`): the Captain role's contract. Every statement names a packet item, carries its
exact state and uses a phrase approved for that state; unknowns, verification and status must all be stated.
