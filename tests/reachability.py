#!/usr/bin/env python3
"""MUTANT REACHABILITY AUDIT.

A kill only means something if the owning test actually EXECUTES the guard the mutant removes. For every mutant this
runs its owning test on an UNMUTATED copy with the probe watching the exact first line of each edit -- in the test
process and in every worker process it spawns.

RULE: a mutant's FIRST edit is its GUARD (the check it removes); any further edits are GLUE that make the mutant
coherent. Glue may legitimately be unreachable in the unmutated program BECAUSE the guard works (M17: with WHITEBOXX
down, the read-gate call it rewrites is never reached, since the guard refuses first). So:
  REACHED     the guard line executed under the owning test (unreached glue lines are reported, not hidden)
  UNREACHED   the guard line never executed: the mutant's verdict proves nothing about that guard
Writes evidence/reachability-results.json. Exit status 0 only if every mutant is REACHED.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import mutation as MU  # noqa: E402

PROBE = os.path.join(ROOT, "tests", "probe")


def target_lines(path, edits):
    with open(path) as f:
        src = f.read()
    out = []
    for old, _ in edits:
        if src.count(old) != 1:
            return None
        out.append(src[:src.index(old)].count("\n") + 1)       # the physical line where the edit begins
    return out


def main():
    sys.path.insert(0, ROOT)
    from umbrella.integrity import stability as S_          # Track 2 §003
    own = ["evidence/reachability-results.json"]
    start = S_.snapshot(ROOT, own)
    results = []
    for name, rel, edits, owner in MU.MUTANTS:
        copy = MU.fresh_copy()
        path = os.path.realpath(os.path.join(copy, rel))
        lines = target_lines(path, edits)
        if lines is None:
            results.append({"mutant": name, "verdict": "INVALID", "owner": owner})
            print("INVALID   ", name, flush=True)
            shutil.rmtree(os.path.dirname(copy))
            continue
        out = tempfile.mktemp(prefix="probe-hits-")
        env = dict(os.environ, UMBRELLA_SOURCE_REPO=ROOT, UMBRELLA_WORKSPACE=os.environ.get("UMBRELLA_WORKSPACE", os.path.dirname(ROOT)),
                   PYTHONPATH=PROBE + os.pathsep + os.environ.get("PYTHONPATH", ""),
                   UMBRELLA_PROBE_TARGETS=";".join("%s:%d" % (path, n) for n in lines), UMBRELLA_PROBE_OUT=out)
        p = subprocess.run([sys.executable, "-m", "unittest", owner], cwd=os.path.join(copy, "tests"), env=env,
                           capture_output=True, text=True, timeout=900)
        hits = set()
        if os.path.exists(out):
            with open(out) as f:
                hits = {int(ln.rsplit(":", 1)[1]) for ln in f if ln.strip()}
            os.remove(out)
        guard, glue = lines[0], lines[1:]
        verdict = "REACHED" if guard in hits else "UNREACHED"
        results.append({"mutant": name, "file": rel, "guard_line": guard, "glue_lines": glue,
                        "glue_unreached": [n for n in glue if n not in hits], "owner": owner,
                        "owner_passed_unmutated": p.returncode == 0, "verdict": verdict})
        print("%-10s %s%s" % (verdict, name, "  (glue unreached: %s)" % [n for n in glue if n not in hits]
                                if [n for n in glue if n not in hits] else ""), flush=True)
        shutil.rmtree(os.path.dirname(copy))
    counts = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    stab = S_.compare(start, S_.snapshot(ROOT, own))
    ok = counts.get("REACHED", 0) == len(results) and all(r.get("owner_passed_unmutated") for r in results)
    with open(os.path.join(ROOT, "evidence", "reachability-results.json"), "w") as f:
        json.dump({"results": results, "counts": counts, "sourceStability": stab,
                   "verdict": S_.verdict(ok, stab, "ALL_REACHED", "NOT_ALL_REACHED")}, f, indent=1, sort_keys=True)
    print(json.dumps(counts))
    sys.exit(0 if S_.evidence_ok(ok, stab) else 1)


if __name__ == "__main__":
    main()
