# UMBRELLA — MIND ADAPTER

`umbrella/adapters.py: MindAdapter` + `umbrella/workers/mind_host.py`.

**Surfaces used**, all listed in MIND's contract: `MindPlatform` (Platform API 1.3.0: `report`, `ingest`, `anchor`,
`register_source`, `reveal_secret`, `doctor`, `to_json`) and `mind_language.nl.ask`. No internal engine is imported
and MIND's store is never read directly.

**Handshake.** The worker reports commit, tree, count of tracked modifications and `PLATFORM_API_VERSION`. Any
difference from the manifest is `INCOMPATIBLE` and the worker is stopped (R13, H-downgrade, M18).

**Output.** Serialised with MIND's own `MindPlatform.to_json`, wrapped with system and candidate, digested inside
the worker. UMBRELLA re-checks the digest (M24), the claimed system (M25) and the candidate, then carries it verbatim.

**Writes.** There is no public write method. `execute_protected` is reached only from the WHITEBOXX worker's
`execute()` callback, checks that the capability is `PROTECTED_WRITE` and that the payload matches the digest
WHITEBOXX executed against. The worker refuses a write without a ticket.

**May not:** invent, upgrade UNKNOWN, erase a refusal, grant authority, fabricate reasoning. MIND's `understood:
false` becomes outcome `DECLINED` with MIND's prose intact.

**Residual limit (F-U8).** Frozen MIND cannot verify a WHITEBOXX ticket; the ticket check is UMBRELLA-side. A
compromised UMBRELLA process could therefore write to MIND's store. Closing this needs a MIND-side verifier, which
the frozen candidate does not have: `ADAPTER_REQUIRED`.
