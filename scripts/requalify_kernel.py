#!/usr/bin/env python3
"""RE-QUALIFY THE WHITEBOXX KERNEL before UMBRELLA relies on it.

WHITEBOXX's own manifest classifies its kernel (WBC-MEGA-002 lineage) as HISTORICAL, so its 24 batteries are not in
WHITEBOXX's current gate. This runs all of them against the frozen WHITEBOXX commit in a DISPOSABLE clone (the
batteries rewrite their own receipts, which would break the frozen checkout's identity), then compares every receipt
with the one WHITEBOXX recorded, ignoring only the machine path. Writes evidence/kernel-requalification.json.
Usage: python3 scripts/requalify_kernel.py --wbx-bundle PATH
"""
import argparse, json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.manifests import WHITEBOXX_MANIFEST  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wbx-bundle", required=True)
    a = ap.parse_args()
    pin = WHITEBOXX_MANIFEST["candidateIdentity"]
    work = tempfile.mkdtemp(prefix="kernel-requal-")
    repo = os.path.join(work, "wbx")
    subprocess.run(["git", "clone", "-q", a.wbx_bundle, repo], check=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "checkout", "-q", pin["commit"]], cwd=repo, check=True)
    tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=repo, capture_output=True, text=True).stdout.strip()
    env = dict(os.environ, WBC_ROOT=repo, PYTHONDONTWRITEBYTECODE="1")
    batteries = sorted(f for f in os.listdir(os.path.join(repo, "tests")) if f.startswith("test_wbk"))
    runs = []
    for b in batteries:
        p = subprocess.run([sys.executable, os.path.join("tests", b)], cwd=repo, env=env, capture_output=True,
                           text=True, timeout=600)
        runs.append({"battery": b, "returncode": p.returncode, "last": (p.stdout.strip().splitlines() or [""])[-1]})
    differ, checks = [], 0
    for f in sorted(x for x in os.listdir(repo) if x.startswith("evidence-wbk") and not x.endswith("-mutants.json")):
        now = json.load(open(os.path.join(repo, f)))
        was = json.loads(subprocess.run(["git", "show", "HEAD:" + f], cwd=repo, capture_output=True, text=True).stdout)
        now.pop("root", None), was.pop("root", None)
        checks += now.get("total", 0)
        if now != was:
            differ.append(f)
    ok = (tree == pin["tree"] and len(batteries) == 24 and all(r["returncode"] == 0 for r in runs) and not differ)
    out = {"verdict": "REQUALIFIED" if ok else "NOT_REQUALIFIED", "whiteboxxCommit": pin["commit"], "tree": tree,
           "batteries": runs, "checks": checks, "receiptsDifferingBeyondMachinePath": differ,
           "note": "WHITEBOXX's own kernel mutant receipts were not re-run; the disposable clone is discarded"}
    with open(os.path.join(ROOT, "evidence", "kernel-requalification.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("KERNEL: %s | batteries %d/%d green | checks %d | receipts differing: %s"
          % (out["verdict"], sum(r["returncode"] == 0 for r in runs), len(runs), checks, differ or "none"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
