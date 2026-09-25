#!/usr/bin/env python3
"""Quick mutant check for the builder, done RIGHT (F-U90): for each selected mutant, (1) its pattern must hit exactly
once -- otherwise nothing was mutated and the verdict is INVALID; (2) its owning test must pass on the UNMUTATED copy
(the control); (3) only then does a failing owner count as a kill.   check_mutants.py PREFIX [PREFIX ...]"""
import os, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import mutation as MU  # noqa: E402

VERDICT = {"FAILED": "KILLED", "PASSED": "SURVIVED", "ERRORED": "CRASH"}


def check(name, path, edits, owner):
    with open(os.path.join(ROOT, path)) as f:
        src = f.read()
    missed = [o for o, _ in edits if src.count(o) != 1]
    if missed:
        return "-", "INVALID", "PATTERN NOT FOUND EXACTLY ONCE: %r" % missed[0][:50]
    clean = MU.fresh_copy()
    control = MU.run_test(clean, owner)[0]
    shutil.rmtree(os.path.dirname(clean))
    copy = MU.fresh_copy()
    for o, n in edits:
        src = src.replace(o, n)
    with open(os.path.join(copy, path), "w") as f:
        f.write(src)
    verdict = VERDICT[MU.run_test(copy, owner)[0]]
    shutil.rmtree(os.path.dirname(copy))
    return control, verdict, "" if (control == "PASSED" and verdict == "KILLED") else "NOT A VALID KILL"


def main(prefixes):
    invalid = 0
    for name, path, edits, owner in MU.MUTANTS:
        if not name.split()[0].startswith(tuple(prefixes)):
            continue
        control, verdict, note = check(name, path, edits, owner)
        invalid += bool(note)
        print("%-6s control %-7s mutant %-8s %s" % (name.split()[0], control, verdict, ("<-- " + note) if note else ""))
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
