# UMBRELLA — NEUTRAL CONTRACT FOR AN INDEPENDENT REVIEWER (PACKAGE A)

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
(they arrive in Package B, after your first report). A difference is itself a finding.

## 4. Out of scope for this review
The internal correctness of MIND and WHITEBOXX (each deserves its own review), any real product other than MIND
(none is connected), any network deployment (none exists), and the Observatory page's looks.

## 5. How to report
Use `RESULT-TEMPLATE.md`. For every finding: the claim it breaks, a reproduction, and whether you judge it a defect,
a documented limit, or a misunderstanding of the claim. "Could not break X" is a result too — say what you tried.
