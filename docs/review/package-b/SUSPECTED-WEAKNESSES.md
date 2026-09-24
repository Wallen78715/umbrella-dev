# PACKAGE B — the builder's own suspected weak points

Withheld from Package A so the first review pass is not steered. Open only after your independent first report.

## 4. Where the builder is most likely wrong — attack these first
1. **The in-process trust boundary.** The single MIND write gateway and the Edge-delivery rule are enforced inside
   one Python process; a source scan shows no module bypasses them, but anything running in that process could.
   Is any bypass reachable from *outside* (an envelope, a worker reply, a file)?
2. **A stalled — not crashed — Trust Core.** Edges keep acting on still-valid cached policy until a probe times out
   (finding F-U48). How large is that window in practice, and what can a write achieve inside it?
3. **The revocation race and degraded reads** (60 s cap, opt-in, READ + PUBLIC/INTERNAL only).
4. **Canonicalization.** Every binding (payload digests, capability proofs, signatures) uses one canonical-JSON
   function (`umbrella/canonical.py`). Look for two different payloads with one digest in practice — floats,
   Unicode normalisation, duplicate keys, `bool`/`int` confusion.
5. **Replay across restarts** (nonce, seen-transaction and capability-use files; what if they are deleted?).
6. **Shadowed guards.** Twice (F-U20, F-U46) two guards hid each other from mutation testing. Look for more.
7. **Test specificity.** Many owning tests match exact reason strings. Could a guard be removed while an equivalent
   string is still produced elsewhere?
8. **Key and file handling.** Founder and Core private keys are 0600 files; the builder ran as root, where file
   modes do not bind (F-U1). Evidence is hash-chained but not anchored off the machine.
9. **The frozen-identity checks** in `scripts/materialize.py` and the gate: can a modified checkout pass them?

10. **The federation's truth law.** Claim states and verification states are meant never to mix, and no role may
   originate a state beyond its ceiling (`umbrella/federation/truth.py`). Look for any path that strengthens a state.
11. **Gates the machine may not open.** Founder decisions, kill-switch restores, incident closure and gated jobs all
    require a signed decision; the work engine claims it can never approve its own gated work. Try to make it.
12. **Registry honesty.** A Founder-stated status must never appear as an observed one (`umbrella/portfolio/`).

The builder's own list of findings, including every defect it caught in itself, is `UMBRELLA-FINDINGS.md`.

