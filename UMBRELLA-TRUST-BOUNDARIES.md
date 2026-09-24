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
- The UMBRELLA orchestrator process routes the MIND write callback. If it were compromised it could write to MIND's
  store without authority, because frozen MIND cannot verify a ticket (F-U8).
- Read sessions are bearer handles: holding a session id and claiming its principal is enough to read (F-U7).
  Protected actions are unaffected.
- The Founder private key is protected only by file mode 0600 (F-U9).
- Running as root defeats the read-only file modes on the frozen checkouts; modification is detected, not prevented
  (F-U1).

None of these properties has been independently reviewed.
