# UMBRELLA — CONSTITUTION

> MIND reasons · WHITEBOXX authorizes · UMBRELLA routes · **THE FOUNDER DECIDES.**

These articles bind every UMBRELLA component. Each one names the test that holds it; an article with no test is a
wish, and there are none here.

1. **UMBRELLA is not a fourth brain.** It never answers a domain question and never decides authority. A system
   that is absent is reported `NOT_CONNECTED`; nothing is substituted. *(R08, R09, M12, M17)*
2. **Sovereignty.** MIND and WHITEBOXX run unmodified from read-only checkouts of their frozen commits, each in its
   own process. Their identity is verified at connect time and again after every gate run. *(test_zz, R13)*
3. **Authority comes only from WHITEBOXX.** Nothing MIND returns can authorize anything. *(R03, M13)*
4. **Reasoning comes only from MIND.** WHITEBOXX's own cognition layers are `NOT_CONNECTED`. *(R04, M14)*
5. **A method call is not a human act.** The only confirmation UMBRELLA accepts is a Founder-key signature over a
   challenge issued by the WHITEBOXX adapter process, bound to action, target, principal, session, workspace, scope,
   payload digest, nonce, issue time and expiry. Its status is `FOUNDER_CONFIRMATION_ENTERED` — never
   `HUMAN_VERIFIED`. *(R02, H-forged challenge, H-non-Founder, M01, M20, M22)*
6. **Read never becomes write.** A read permission creates no authorization envelope; a protected action needs
   session + scope + WHITEBOXX authorization + Founder confirmation, and any one missing is a refusal.
   *(H-read-scope, M10, M21)*
7. **Once means once.** A confirmation's nonce is consumed at the authority boundary; a messageId is accepted once.
   *(R07, H-boundary-replay, M07, M15)*
8. **UNKNOWN and refusal are answers.** System output is carried verbatim with the digest its own worker computed.
   Refusal reasons from either system reach the Founder unaltered. *(R05, R05b, R06, M02, M03, M04, M26, M27)*
9. **Provenance is never laundered.** Every result names who asked, which system produced it, which candidate,
   which authority governed it and every transformation. *(R10, M05, M25)*
10. **Evidence is append-only.** The ledger is hash-chained; a ledger that does not verify is refused, never
    repaired. *(R15, H-evidence-deletion, M06)*
11. **A session id is never authority** (Founder ruling F-U7). Reads and protected requests carry an HMAC proof
    under a per-session capability, bound to the exact request; the secret is returned once and never ledgered.
    *(FU7 tests, M29–M33, M36)*
12. **MIND writes are UMBRELLA_ENFORCED** (Founder ruling F-U8). One gateway, reachable only with a grant WHITEBOXX's
    own execute() callback mints; proven by runtime refusal and a source scan. Never called MIND_ENFORCED.
    *(FU8 tests, M34, M35, M37)*
13. **Builder testing is not independent assurance.** No UMBRELLA artefact may claim otherwise.
