# FEDERATION — EXTERNAL BLOCKERS AND FOUNDER DECISIONS

| item | status | needs |
|---|---|---|
| Captain Commander adapter | BLOCKED_EXTERNAL; contract ready, proven on TEST-COMMUNICATOR-A | frozen bundle, identity, interface contract, authority ceiling, gate evidence |
| Lion Beat product bridge (§032) | BLOCKED_EXTERNAL | frozen bundle + interface contract |
| Lion Land, CyberKidz, HealthKidz (§033–035) | NOT_CONNECTED / CONTRACT_READY | frozen bundles |

## FOUNDER DECISION REQUIRED — a conflict between two of your rulings
- Phase 0 ruling 2 (binding): "MIND reasoning calls require a valid WHITEBOXX session and sufficient scope."
  Implemented and mutation-proven: with WHITEBOXX down, MIND cannot be reached (fail closed).
- Phase C directive §012: "WHITEBOXX unavailable — MIND may still reason, but outputs must remain UNVERIFIED ADVISORY."
These cannot both hold. The builder has NOT changed the Phase 0 behaviour. Options: (a) keep fail-closed;
(b) allow MIND reads WITHOUT a WHITEBOXX session only while WHITEBOXX is unreachable, labelled UNVERIFIED ADVISORY,
reads only, never writes — which removes WHITEBOXX's read gate exactly when it is down.
