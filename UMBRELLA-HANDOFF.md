# UMBRELLA — HANDOFF (UMBRELLA-01, Phase 1A bridge hardening)

**State:** the MIND × WHITEBOXX conjunction is built and builder-tested. Not independently reviewed. Not deployed.
Builder: Claude Opus 5.5.

## What you need
| artefact | sha256 |
|---|---|
| `umbrella-orchestrator.bundle` (this repository) | see `umbrella-orchestrator.bundle.sha256` |
| `MIND-MASTER.bundle` (frozen MIND) | `f54f6cbc06aeccb3f6907697e276d6a4e7dbadc94d01c90994aa8447c50ec181` |
| `whiteboxx-pre-external-01.bundle` (inside `WHITEBOXX-PRE-EXTERNAL-01-HANDOFF.zip` → `02_SOURCE/`) | `81fb7ffeadbc7f0f7a444e4e598ececb6303512b5b7a6dbd7e4018d3ad685286` |
Requirements: Python 3.12, git, and the `cryptography` package.

## Reconstruct
```bash
git clone umbrella-orchestrator.bundle umbrella && cd umbrella
python3 scripts/materialize.py --mind-bundle /path/MIND-MASTER.bundle \
    --wbx-bundle /path/whiteboxx-pre-external-01.bundle --dest /path/frozen-systems
export UMBRELLA_MIND_ROOT=/path/frozen-systems/mind UMBRELLA_WBX_ROOT=/path/frozen-systems/whiteboxx
python3 scripts/gate.py 3          # expect: UMBRELLA GATE: PASS | runs=3 tests=… frozen_unchanged=True
python3 tests/mutation.py          # expect every mutant KILLED
python3 tests/reachability.py      # expect every mutant's guard line REACHED by its owning test
```
`materialize.py` refuses a bundle whose sha256, commit or tree differs from the pin.

## Where the truth is
`evidence/gate-results.json` and `evidence/mutation-results.json` name the UMBRELLA commit they ran at.
`UMBRELLA-TEST-EVIDENCE.md` is generated from them. The commit after the tested one adds evidence files only.

## Founder use (today)
The Founder key is created with `umbrella.founder.generate_keypair` and signed challenges with
`umbrella.founder.sign_challenge`, on the Founder's side. There is no CLI or cockpit yet (not in Phase 1 scope).

## Open, in order
1. F-U7 and F-U8 are resolved by Founder ruling (see findings). Clients must speak protocol 1.1.0 and hold the
   session capability returned once at session open.
2. `reveal_secret` remains practically unreachable for a Founder until MIND has a read surface that names secrets
   (F-U15) — a MIND-side decision.
3. Re-pin MIND if the NEXT-02 lineage earns a new freeze (F-M4).
4. Independent hostile review of UMBRELLA, MIND and WHITEBOXX by someone who did not build them.

## Phase 6 note
The Trust Core runs as its own process (`umbrella/workers/core_host.py`), started by `CoreClient`. The mesh
battery's `ProcessBoundary` and `Degraded` classes are the Core/Edge process-boundary, degraded-read and
restart/persistence batteries; they run inside `scripts/gate.py`. Degraded reads are OFF unless a route operation
declares `degraded_read_seconds` (READ, PUBLIC or INTERNAL, at most 60).
