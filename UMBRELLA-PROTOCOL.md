# UMBRELLA — CANONICAL PROTOCOL 1.1.0

One envelope for everything that enters UMBRELLA (`umbrella/protocol.py`). Unknown fields are rejected: there is
no room for an authority, approval, result or truth field supplied by a caller.

| field | rule that justifies it |
|---|---|
| `protocolVersion` | must equal `1.1.0`; never negotiated down (1.0.0 clients are refused) |
| `messageId` | accepted once, ever (ledger-backed) |
| `correlationId` | the mission id |
| `causationId` | the messageId this responds to |
| `timestamp` | recorded, never trusted for authority |
| `sourceSystem` | inbound only from `FOUNDER_CHANNEL` or `CLIENT`; systems never send inbound messages |
| `destinationSystem` | must be `UMBRELLA`; the caller does not choose the route |
| `messageType` | `SESSION_OPEN_REQUEST`, `SESSION_OPEN_CONFIRM`, `REASONING_REQUEST`, `PROTECTED_ACTION_REQUEST`, `PROTECTED_ACTION_CONFIRM`, `HEALTH_REQUEST`, `CAPABILITY_REQUEST`. `RESULT`/`CHALLENGE` are outbound only |
| `principal` | a claim; WHITEBOXX establishes whether it holds |
| `session` | WHITEBOXX session **identifier** — never authority by itself |
| `sessionProof` | HMAC-SHA256 under the session capability over messageId, correlationId, principal, session, capability, payloadDigest, timestamp; verified, windowed and consumed by the WHITEBOXX adapter |
| `capability` | must be declared in a manifest and match the message type |
| `payload`, `payloadDigest` | sha256 of canonical JSON; binds confirmations to exact bytes |

**Outbound RESULT** adds `outcome` (`ANSWERED`, `DECLINED`, `READ_REFUSED`, `SESSION_OPENED`, `SESSION_REFUSED`,
`CHALLENGE_ISSUED`, `EXECUTED`, `REFUSED`, `NOT_EXECUTED`, `FAILED`, `UNKNOWN`, `NOT_CONNECTED`, `INCOMPATIBLE`,
`REJECTED`, `NOT_CAPABLE`, `HEALTH`, `CAPABILITIES`), `reasons`, `systemResults` (each the producing worker's result
verbatim plus its `resultDigest`), `authority` (WHITEBOXX's decision verbatim), `provenance`
(`requestedBy`, `producedBy`, `authorityBy`, `transformations`) and `evidenceRefs` (ledger hashes).

`outcome` is a routing summary. It never replaces a truth class: MIND's classes, including `UNKNOWN`, stay inside
`systemResults[].output` exactly as MIND wrote them.

**Challenge** (issued by the WHITEBOXX adapter): `kind, challengeId, nonce, principal, session, workspace, action,
target, scope, payloadDigest, issuedAt, expiresAt, protocol`. **Confirmation**: `{challengeId, signer, signature}`,
an Ed25519 signature over the canonical challenge.
