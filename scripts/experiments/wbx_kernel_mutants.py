#!/usr/bin/env python3
"""CROSS-PROJECT EXPERIMENT X-01 (§102): Umbrella's reachability probe applied to WHITEBOXX's OWN kernel mutation
campaign. WHITEBOXX's harness writes `"target_reachable": True` as a literal -- it never measures it. This experiment,
in a DISPOSABLE clone of frozen WHITEBOXX (never the frozen checkout):
  1. re-runs WHITEBOXX's own campaign with WHITEBOXX's own harness (`--mutants`) and compares with its receipts;
  2. measures, with Umbrella's cross-process probe, whether each mutant's target line executes during its battery.
Writes evidence/experiments/wbx-kernel-mutants.json. WHITEBOXX is not modified; the result is advice to WHITEBOXX.
"""
import ast, json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from umbrella.manifests import WHITEBOXX_MANIFEST  # noqa: E402
PROBE = os.path.join(ROOT, "tests", "probe")


def mutants_of(path):
    tree = ast.parse(open(path).read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "MUTANTS" for t in node.targets):
            return ast.literal_eval(node.value)
    return {}


def main(wbx_bundle):
    pin = WHITEBOXX_MANIFEST["candidateIdentity"]
    work = tempfile.mkdtemp(prefix="x01-")
    repo = os.path.join(work, "wbx")
    subprocess.run(["git", "clone", "-q", wbx_bundle, repo], check=True, capture_output=True)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "checkout", "-q", pin["commit"]], cwd=repo, check=True,
                   capture_output=True)
    env0 = dict(os.environ, WBC_ROOT=repo, PYTHONDONTWRITEBYTECODE="1")
    rows, summary = [], {"batteries": 0, "mutants": 0, "rerun_killed": 0, "receipt_killed": 0, "reachable": 0,
                         "unreachable": [], "rerun_differs_from_receipt": []}
    for b in sorted(f for f in os.listdir(os.path.join(repo, "tests")) if f.startswith("test_wbk")):
        bpath = os.path.join(repo, "tests", b)
        muts = mutants_of(bpath)
        if not muts:
            continue
        summary["batteries"] += 1
        receipt_file = [f for f in os.listdir(repo) if f.startswith("evidence-" + b[5:10]) and f.endswith("-mutants.json")]
        receipt = json.load(open(os.path.join(repo, receipt_file[0]))) if receipt_file else {"mutants": []}
        before = {m["id"]: m.get("outcome") for m in receipt["mutants"]}
        # (2) reachability: one battery run, every anchor watched, in every process of the run
        targets = {}
        for mid, (rel, old, new, exp) in muts.items():
            src = open(os.path.join(repo, rel)).read()
            if src.count(old) == 1:
                targets[mid] = (os.path.realpath(os.path.join(repo, rel)), src[:src.index(old)].count("\n") + 1)
        out = os.path.join(work, "hits-" + b)
        env = dict(env0, PYTHONPATH=PROBE, UMBRELLA_PROBE_OUT=out,
                   UMBRELLA_PROBE_TARGETS=";".join("%s:%d" % t for t in set(targets.values())))
        subprocess.run([sys.executable, bpath], cwd=repo, env=env, capture_output=True, timeout=600)
        hits = set()
        if os.path.exists(out):
            hits = {(ln.rsplit(":", 1)[0], int(ln.rsplit(":", 1)[1])) for ln in open(out) if ln.strip()}
        # (1) WHITEBOXX's own campaign, WHITEBOXX's own harness
        subprocess.run([sys.executable, bpath, "--mutants"], cwd=repo, env=env0, capture_output=True, timeout=1800)
        rerun = {m["id"]: m.get("outcome") for m in json.load(open(os.path.join(repo, receipt_file[0])))["mutants"]} \
            if receipt_file else {}
        for mid in muts:
            reach = mid in targets and targets[mid] in hits
            summary["mutants"] += 1
            summary["reachable"] += reach
            summary["rerun_killed"] += rerun.get(mid) == "KILLED"
            summary["receipt_killed"] += before.get(mid) == "KILLED"
            if not reach:
                summary["unreachable"].append(mid)
            if rerun.get(mid) != before.get(mid):
                summary["rerun_differs_from_receipt"].append({"mutant": mid, "receipt": before.get(mid), "rerun": rerun.get(mid)})
            rows.append({"battery": b, "mutant": mid, "receiptOutcome": before.get(mid), "rerunOutcome": rerun.get(mid),
                         "receiptClaimsReachable": True, "measuredReachable": reach,
                         "anchor": "%s:%d" % (os.path.relpath(targets[mid][0], repo), targets[mid][1]) if mid in targets else None})
    os.makedirs(os.path.join(ROOT, "evidence", "experiments"), exist_ok=True)
    with open(os.path.join(ROOT, "evidence", "experiments", "wbx-kernel-mutants.json"), "w") as f:
        json.dump({"experiment": "X-01", "whiteboxxCommit": pin["commit"], "summary": summary, "rows": rows,
                   "ceiling": "builder-run; disposable clone; WHITEBOXX unmodified; battery-level reachability "
                              "(the anchor line executes during the battery), not per-check attribution"}, f, indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main(sys.argv[1])
