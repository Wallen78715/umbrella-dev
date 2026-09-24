# FEDERATION THREAT MODEL (§059) — every threat mapped to the control and the test that owns it

| threat | control | owning proof |
|---|---|---|
| prompt injection through product data | product records reach MIND only after WHITEBOXX verification; MIND output is never authority | j01–j03, M02, R05 |
| model hallucination presented as fact | MIND answers are ADVISORY; truth axes never mix; communicator phrases tied to states | f01, f05, FD01–FD03, FD14 |
| verification spoofing | claims and records signed; WHITEBOXX checks signatures and currentness itself | s02 (synergy), j01, MB01, FJ01 |
| authority escalation | role ceilings; signed Founder decisions; single MIND write gateway; kill-switch restore gated | f02, R02, FU7, PS02 |
| credential / key leakage | keys 0600, never in evidence; evidence scanned for secrets | m17, F-U1 (root ceiling) |
| cross-product leakage | capabilities bound to route, principal, destination; synthetic nodes cannot take real names | m05, m06, m14 |
| stale or replayed data | freshness law; durable nonces; late replies discarded | f03, FD05, FD11–FD12, MP16 |
| dependency compromise | third-party imports inventoried mechanically (`COMPONENTS.json`) | component_inventory.py |
| agent / worker misbehaviour | workers pinned to identities; hostile communicators refused; kill switch | c04, f05, S01 |
| evidence tampering | hash chains; disk-vs-memory comparison opens an incident | M06, S02, PS04 |
| frozen-system drift | live identity checks; the gate checks all three frozen systems | S03, gate (F-U64) |
| silent degradation | partial results name missing layers; circuit breaker; timeouts never success | f09, s04, FD22–FD24 |
| supply-chain / UI defects | visual QA before publication; publication is Founder-gated | X-02, JOB-0002 |

**Residual risks (not controlled here):** anything running inside the UMBRELLA process can bypass in-process checks
(F-U8 ceiling); a stalled Core is noticed only at the next probe (F-U48); key files do not bind under root (F-U1);
evidence is not anchored off this machine; nothing is independently reviewed.
