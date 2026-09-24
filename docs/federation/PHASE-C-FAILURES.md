# PHASE C — FAILURE REGISTER

| # | hypothesis | what happened | reason | risk | retry? |
|---|---|---|---|---|---|
| 1 | "absence propagates" needs its own guard in `derive()` | mutant FD02 removing it SURVIVED | the strength ladder already puts every absent state lowest, so absence wins anyway; the guard's real job is to NORMALISE absence to UNKNOWN so a derivation can never carry UMBRELLA-only routing states | none once tested | done: the normalisation is now asserted |
| 2 | FD06's owning test fails when the signature check is removed | it CRASHED (`[0]` on an empty list) | a brittle assertion in the builder's test | a guard left unproven | done: assertion made failure-safe |
| 3 | journey 1 run time equal to another battery's (2.858 s) meant a wrong module ran | verified with `-v`: the right tests ran; next run 2.926 s | coincidence | none | no |
