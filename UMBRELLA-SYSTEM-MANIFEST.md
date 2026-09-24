# UMBRELLA — SYSTEM MANIFEST CONTRACT

A sovereign system is described by a manifest (`umbrella/manifests.py`, `validate_manifest`). A system is
registrable only if validation returns no violations.

| field | meaning |
|---|---|
| `manifestVersion` | `1.0` |
| `systemId`, `systemVersion`, `role` | role is `REASONING` or `AUTHORITY` |
| `candidateIdentity` | full 40-hex `commit` and `tree`, tag, bundle sha256 — checked at connect time |
| `protocolVersions` | UPPER-CASE keys are compared with the running system's handshake; mismatch is `INCOMPATIBLE` |
| `capabilities` | namespaced `<system>.<name>`; kind `READ`, `PROTECTED_WRITE` or `AUTHORITY` |
| `notConnected` | what the system has that UMBRELLA deliberately does not reach, with the reason |
| `healthContract`, `evidenceContract`, `failureModes` | as read from the frozen artefacts |

Validation rules: a `PROTECTED_WRITE` capability must require all four of `SESSION`, `SCOPE`,
`WHITEBOXX_AUTHORIZATION`, `FOUNDER_CONFIRMATION`; only an `AUTHORITY` system may offer `AUTHORITY` capabilities.

## MIND (role REASONING)
Commit `47f41a40c42bcfad96d158ea300e31cd4d3d77d2`, tree `3f6158e212a92d7d952a1628354ab629a7da6c9c`, tag
`mind-realfilm-repair-01-candidate`, bundle sha256 `f54f6cbc…c50ec181`, `PLATFORM_API_VERSION` 1.3.0.
Truth classes carried: OBSERVATION, DERIVED_VIEW, UNKNOWN, FALSE_BELIEF, SINCERE_BUT_FALSE, POSSIBLE_LIE_OR_ERROR,
NEEDS_REVIEW, MIS_ATTACHED, ORPHANED, STALE.

## WHITEBOXX (role AUTHORITY)
Commit `469293d8642844288186b33772b48ec6c1871119`, tree `ac3f1c1a5b92e09a9c0314352c2a934961766d17`, review bundle
sha256 `81fb7ffe…d685286`. The tag `whiteboxx-pre-external-01` exists only in the estate bundle (finding F-W2).
