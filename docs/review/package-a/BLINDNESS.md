# How blind is this package? Procedurally, not technically.

Package A withholds the builder's suspected weak points, findings and evidence. But the candidate you reproduce is a
complete repository, and it carries its builder's documentation. Removing those files would change the candidate's
identity, so they are still in the bundle. **During your blind first pass, please do not open:**

- `UMBRELLA-FINDINGS.md`, `evidence/`, `docs/federation/`, `docs/trust-mesh/`, `docs/review/`, `docs/portfolio/`
- `tests/mutation.py` (it is the builder's own list of attacks)

Phase 1 (blind): read `CONTRACT.md`, run `./reproduce.sh quick`, attack the contract, write your report.
Phase 2: run `./reproduce.sh full` (it executes the builder's mutation list), then ask for Package B and reconcile.
