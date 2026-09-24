#!/usr/bin/env bash
# UMBRELLA independent reproduction.   ./reproduce.sh [quick|full] [empty-work-dir]
#   quick : verify inputs, rebuild, gate x3                              (~2 minutes)
#   full  : quick + the mutation campaign + the reachability audit       (~40 minutes)
# Needs: git, Python 3.12, and the Python package `cryptography`.
set -euo pipefail
MODE="${1:-quick}"
WORK="${2:-$(mktemp -d)}"
KIT="$(cd "$(dirname "$0")" && pwd)"
TAG="umbrella-08-federation-candidate-1"
TESTED="fd9cdb6"                     # the tag's commit adds evidence on top of this tested code

[ -z "$(ls -A "$WORK" 2>/dev/null)" ] || { echo "work dir must be empty: $WORK"; exit 2; }
python3 -c "import cryptography" 2>/dev/null || { echo "missing Python package: cryptography"; exit 2; }
echo "== 1. inputs match their published checksums";  (cd "$KIT/inputs" && sha256sum -c ../SHA256SUMS)
echo "== 2. UMBRELLA from its bundle, at the candidate tag"
git clone -q "$KIT/inputs/umbrella-orchestrator.bundle" "$WORK/umbrella"
cd "$WORK/umbrella" && git -c advice.detachedHead=false checkout -q "$TAG"
echo "   tag -> $(git rev-parse --short HEAD); tested code $TESTED"
OUTSIDE=$(git diff --name-only "$TESTED" HEAD | grep -v -E '^(evidence/|UMBRELLA-TEST-EVIDENCE\.md$|docs/trust-mesh/)' || true)
[ -z "$OUTSIDE" ] || { echo "UNEXPECTED: the evidence commit changes more than evidence: $OUTSIDE"; exit 1; }
echo "== 3. MIND and WHITEBOXX materialized from their own bundles, checked against the pins"
python3 scripts/materialize.py --mind-bundle "$KIT/inputs/MIND-MASTER.bundle" \
        --wbx-bundle "$KIT/inputs/whiteboxx-pre-external-01.bundle" --dest "$WORK/frozen" > "$WORK/env.sh"
. "$WORK/env.sh"
echo "== 4. WHITEBOXX kernel re-qualified before it is relied on (24 batteries, in a disposable clone)"
python3 scripts/requalify_kernel.py --wbx-bundle "$KIT/inputs/whiteboxx-pre-external-01.bundle"
echo "== 5. gate x3 (all batteries; frozen systems must be unchanged afterwards)"
python3 scripts/gate.py 3
if [ "$MODE" = "full" ]; then
  echo "== 6. mutation campaign (every mutant must be KILLED by its owning test)"; python3 tests/mutation.py
  echo "== 7. reachability audit (every mutant's guard must execute under its owning test)"; python3 tests/reachability.py
fi
echo "== done: your results are in $WORK/umbrella/evidence/ -- keep them; the builder's arrive in Package B after your report"
