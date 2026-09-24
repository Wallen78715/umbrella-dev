#!/usr/bin/env python3
"""Quick mutant check for the builder, done RIGHT (F-U90): for each selected mutant, first run its owning test on the
UNMUTATED copy (the control); a kill counts only if the control passed.   check_mutants.py PREFIX [PREFIX ...]"""
import os, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import mutation as MU  # noqa: E402


def main(prefixes):
    bad = 0
    for name, path, edits, owner in MU.MUTANTS:
        if not name.split()[0].startswith(tuple(prefixes)):
            continue
        clean = MU.fresh_copy()
        control = MU.run_test(clean, owner)[0]
        shutil.rmtree(os.path.dirname(clean))
        copy = MU.fresh_copy()
        t = os.path.join(copy, path)
        with open(t) as f:
            src = f.read()
        for o, n in edits:
            src = src.replace(o, n)
        with open(t, "w") as f:
            f.write(src)
        verdict = {"FAILED": "KILLED", "PASSED": "SURVIVED", "ERRORED": "CRASH"}[MU.run_test(copy, owner)[0]]
        shutil.rmtree(os.path.dirname(copy))
        ok = control == "PASSED" and verdict == "KILLED"
        bad += not ok
        print("%-6s control %-7s mutant %-8s %s" % (name.split()[0], control, verdict, "" if ok else "<-- NOT A VALID KILL"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
