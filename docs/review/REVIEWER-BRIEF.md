# UMBRELLA — BRIEF FOR AN INDEPENDENT REVIEWER

You are asked to **break** this, not to confirm it. Everything so far was built and tested by one builder
(Claude Opus 5.5) on one machine. Builder testing is not independent assurance; your review would be the first.

## 1. The claim under review
> MIND and WHITEBOXX remain independent frozen systems, connected through a versioned, evidence-preserving,
> authority-separated UMBRELLA bridge and an UMBRELLA-owned Trust Mesh whose requests, refusals, truth classes,
> scopes, confirmation events and protected operations are mechanically attributable and reproducible.

**Ceilings the builder already concedes:** a Founder confirmation proves possession of the Founder key, not human
presence (`FOUNDER_CONFIRMATION_ENTERED`); MIND writes are `UMBRELLA_ENFORCED`, because frozen MIND cannot check
authority itself; synthetic test nodes prove mesh mechanics only — **no product other than MIND is connected**.

## 2. What is under review
| component | identity | role |
|---|---|---|
| MIND | commit `47f41a4`, tree `3f6158e2…` | reasoning; frozen; run read-only |
| WHITEBOXX | commit `469293d`, tree `ac3f1c1a…` | authority backbone; frozen; run read-only |
| UMBRELLA | tag `umbrella-08-federation-candidate-1`, tested code `fd9cdb6` | bridge, Trust Core, Edge Gates, Fabric, two-brain synergy, federation law, portfolio registry, work engine, safety controls |
| Captain Mind | `3018537` (inside the MIND bundle), connected READ-ONLY | status() only; its command channel is not connected |
| WHITEBOXX kernel | frozen `469293d`, classified HISTORICAL by WHITEBOXX; re-qualified before use | adjudicates provenance and currentness of claims, never truth |

## 3. Reproduce first (one command)
`./reproduce.sh quick` — inputs verified, everything rebuilt from the three bundles, gate ×3.
`./reproduce.sh full` — also the mutation campaign and the reachability audit.
The builder's results: WHITEBOXX kernel re-qualified (24/24 batteries, 377 checks); gate PASS ×3 at 135 tests with all
three frozen systems unchanged; 177/177 mutants KILLED with 111 controls passing; 177/177 mutant guards REACHED
(`builder-evidence/`). A difference is itself a finding.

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

## 5. Out of scope for this review
The internal correctness of MIND and WHITEBOXX (each deserves its own review), any real product other than MIND
(none is connected), any network deployment (none exists), and the Observatory page's looks.

## 6. How to report
Use `RESULT-TEMPLATE.md`. For every finding: the claim it breaks, a reproduction, and whether you judge it a defect,
a documented limit, or a misunderstanding of the claim. "Could not break X" is a result too — say what you tried.
