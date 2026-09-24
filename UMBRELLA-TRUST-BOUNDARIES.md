# UMBRELLA — TRUST BOUNDARIES

| boundary | what crosses | what is enforced |
|---|---|---|
| Founder → UMBRELLA | signed confirmations | UMBRELLA holds only public keys; it cannot sign for the Founder |
| Client → UMBRELLA | envelopes | strict schema, version, digest, once-only messageId, capability declared |
| UMBRELLA → WHITEBOXX worker | data only | WHITEBOXX objects never leave its process; approvals are never accepted from outside it |
| UMBRELLA → MIND worker | Platform API calls | identity-pinned; output digested in-worker; writes only via the execute() callback |
| MIND worker ↔ WHITEBOXX worker | nothing | no channel between them |
| UMBRELLA → frozen checkouts | read | identity verified before and after; see F-U1 |

**What each confirmation proves:** that the holder of the Founder key signed this exact challenge. Not human presence.

**Trusted, and therefore residual risk:**
- **UMBRELLA_ENFORCED writes (F-U8, Founder-approved).** Frozen MIND cannot verify WHITEBOXX authority, so the
  MIND adapter is the reference monitor: one gateway, grants minted only inside WHITEBOXX's execute() callback,
  proven by runtime refusal and a source scan. Code running inside the UMBRELLA process with intent to bypass —
  e.g. calling the worker transport directly — is outside what this can stop; the source scan proves no UMBRELLA
  module does so.
- **Session capabilities (F-U7, resolved).** A session id alone reads nothing. The capability secret lives in the
  requester's hands after one delivery; whoever holds it can read as that session until expiry (900 s default).
- The Founder private key is protected only by file mode 0600 (F-U9).
- Running as root defeats the read-only file modes on the frozen checkouts; modification is detected, not prevented
  (F-U1).

None of these properties has been independently reviewed.
