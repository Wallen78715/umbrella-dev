# UMBRELLA — ARCHITECTURE

```
        FOUNDER (holds the Founder private key; UMBRELLA never does)
           │  signed confirmations
           ▼
   ┌──────────────────────────────┐
   │ UMBRELLA orchestrator process │  protocol validation · replay guard · routing · provenance · ledger
   └──────┬────────────────┬──────┘
          │ JSON lines     │ JSON lines (+ callback during execute)
          ▼                ▼
   ┌────────────┐   ┌──────────────────────────────┐
   │ MIND worker │   │ WHITEBOXX worker = trusted    │
   │ frozen      │◄──┤ adapter process               │
   │ 47f41a4     │   │ frozen 469293d backbone       │
   └────────────┘   └──────────────────────────────┘
      (callback: mind_write, only from inside WHITEBOXX execute())
```

**Processes.** Each frozen system runs in its own OS process started from its read-only checkout
(`scripts/materialize.py`). No memory, module or store is shared. WHITEBOXX objects (sessions, requests,
authority envelopes) never leave the WHITEBOXX worker; only decisions and reasons cross as data.

**Read path** (`REASONING_REQUEST`, capability `mind.ask` / `mind.report`):
UMBRELLA validates → WHITEBOXX `read_gate` (session `touch()`, principal, workspace, `BackboneRequest(path=READ).narrow`)
→ only on `READ_PERMITTED`, MIND via `nl.ask` or `MindPlatform.report` → result carried verbatim.

**Write path** (`PROTECTED_ACTION_REQUEST` → `PROTECTED_ACTION_CONFIRM`, capabilities `mind.ingest`,
`mind.anchor`, `mind.register_source`, `mind.reveal_secret`):
WHITEBOXX adapter checks session and scope, issues a challenge → the Founder signs it outside UMBRELLA →
the adapter verifies the signature against its own stored challenge, checks expiry, consumes the nonce, requires the
Founder role → builds a frozen `AuthorityEnvelope` bound to the payload digest, calls `confirm_by_human()` (its only
call site) → frozen `execute()` → the executor calls back to UMBRELLA, which runs the MIND write → the result
becomes a WHITEBOXX observation. MIND's output and WHITEBOXX's decision are returned side by side, never merged.

**State.** UMBRELLA keeps one append-only ledger (`ledger.jsonl`). Missions are derived from it on read. The
WHITEBOXX adapter persists consumed nonces. MIND keeps its own store under UMBRELLA's state directory, reached only
through MIND's API.

**Modules.** `protocol.py` envelope · `founder.py` confirmation channel · `ledger.py` evidence · `manifests.py`
system manifests · `adapters.py` MindAdapter/WhiteboxAdapter · `rpc.py` worker transport · `orchestrator.py`
routing · `mission.py` mission view · `workers/*_host.py` system hosts.
