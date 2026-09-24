# UMBRELLA — WHITEBOXX ADAPTER

`umbrella/adapters.py: WhiteboxAdapter` + `umbrella/workers/whiteboxx_host.py` — the **trusted adapter process**.

**Frozen surfaces used:** `backbone.session` (`login`, `Session.touch`, `Session.end`, `SessionRefused`) and
`backbone.loop` (`BackboneRequest`, `AuthorityEnvelope`, `execute`, `result_to_observation`, `BoundaryViolation`,
`AuthorityRefused`). Nothing else from WHITEBOXX is imported.

**What it adds, on the UMBRELLA side only:**
- Challenges bound to action, target, principal, session, workspace, scope, payload digest, nonce, issue and expiry.
- Ed25519 verification against the adapter's own stored challenge; nonce consumption persisted to
  `consumed-nonces.jsonl`; Founder role required for protected actions.
- The single `confirm_by_human()` call site, after verification.
- Session capabilities (F-U7): a secret per session, returned once; every read and protected request must carry an
  HMAC proof over the exact request, inside a 60 s timestamp window, before expiry, and never twice.

**What WHITEBOXX itself decides:** session liveness and ending, principal/session/workspace equality, scope
narrowing, one action on one target, single use, envelope TTL, the payload manifest check ("the manifest changed
after the human saw it"), `could_have_occurred`, and the result state.

**Findings carried:** the frozen backbone has no public setter for the human decision; the adapter sets
`req._d["decision"]` exactly as WHITEBOXX's own batteries do (F-W7). Sessions and challenges live in the adapter's
memory and do not survive its restart (F-W8).
