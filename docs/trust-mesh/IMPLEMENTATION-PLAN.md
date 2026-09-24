# TRUST MESH — IMPLEMENTATION PLAN

| phase | content | readiness |
|---|---|---|
| A — foundation | Trust Graph, identities, route contracts + policy engine, capabilities v2, envelope v2, bridge state machine + audit stream, isolation/kill switches, signed policy material | **buildable now in UMBRELLA**, subject to Adjudication 1 |
| B — MIND reference route | re-express the six proven MIND routes as Trust Graph routes behind an Edge; the FLAGSHIP-BRIDGE live states (DISCOVERING … COMPLETE) emitted from real events | buildable now |
| C — second sovereign product | onboard the first non-MIND product | **BLOCKED: no artefact.** Needs a frozen bundle + interface contract |
| D — product-to-product route | one real route through two Edges | **BLOCKED** for real products; possible on synthetic nodes only with Adjudication 2 |
| E — resilience | policy source down, Edge down, product down, revocation, expiry, isolation | buildable for MIND + synthetic nodes |
| F — observatory data | read-only model derived from mesh state | after A–E |
| G — beauty | the cockpit | after F; out of scope now |

Everything reuses Phase 1A mechanisms; nothing proven is replaced for aesthetic reasons. Cryptography stays with
established primitives already in use (Ed25519 via `cryptography`, HMAC-SHA256 from the standard library).

## Adjudication required before Phase A code
**1. Ownership and naming of "WHITEBOXX CORE" and "WHITEBOXX EDGE".** The frozen WHITEBOXX contains neither, and
its own census records federation as never built. Anything built now would be new code outside the WHITEBOXX
repository, running the frozen backbone as its authority engine. Options:
- **(a)** Build them in UMBRELLA as the *Trust Mesh control plane* and *Edge gates*, each Edge powered by a frozen
  WHITEBOXX backbone instance. Artefacts say "powered by WHITEBOXX backbone `469293d`", never "WHITEBOXX CORE", so
  nothing claims WHITEBOXX does what its frozen code does not. A real WHITEBOXX CORE stays SPECIFIED for a future
  WHITEBOXX-owned programme.
- **(b)** Open a WHITEBOXX-owned programme that builds CORE/EDGE as a descendant of the freeze in WHITEBOXX's own
  repository, with its own writer and gates. This is WHITEBOXX development, not UMBRELLA work.

**2. Synthetic nodes.** May Phase D and E use clearly labelled SYNTHETIC test products (never shown as real
products, excluded from the Digital Twin's product list) to prove Edge-to-Edge mechanics before a second real
product exists? If not, those phases wait for a real artefact.

## Status after the Trust Mesh candidates
| phase | status |
|---|---|
| A — foundation | BUILT (umbrella-02) |
| B — MIND reference route | BUILT: MIND is the first real node; the Trust Graph tightens its arm |
| C — second sovereign product | BLOCKED: waiting for a real frozen artefact and interface contract |
| D — product-to-product route | PROVEN ON SYNTHETIC NODES ONLY (synthetic proof ceiling) |
| E — resilience | BUILT: Core down (in-process), Edge restart + Founder re-bind, revocation, isolation, removal, expiry |
| F — observatory data | BUILT: read-only model from evidence + twin snapshot; explains, lists blocked, answers who can write |
| G — beauty | NOT STARTED, by design |

## Status after Phase 6 (separate Core, degraded reads)
| item | status |
|---|---|
| Trust Core as its own process behind a versioned IPC contract | BUILT (F-U43) |
| Edges and products survive Core, Edge and product deaths independently | PROVEN (p01, p03) |
| Writes and protected actions fail closed without a current Core | PROVEN (d01, d06) |
| Opt-in, capped degraded reads with LAST_KNOWN_POLICY_PERMITTED basis | PROVEN on synthetic routes (d01-d05) |
| Revocation race acknowledged; reconciliation removes stale allowances | PROVEN (d02) |
| Measured mesh states for the Observatory | BUILT (d04) |
| NEXT: Phase C -- first real product beyond MIND | WAITING for a frozen artefact and interface contract |
