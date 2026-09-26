#!/usr/bin/env python3
"""COMMIT ONLY WHAT WAS DECLARED (D-T2-018, Integrity Event 1). Stages exactly the declared paths and refuses while any
OTHER change is present in the working tree -- so another run's uncommitted work can never ride along unseen.
    commit_checked.py -m "message" PATH [PATH ...]      (directories allowed; everything else must be clean)"""
import subprocess, sys


def dirty(repo):
    out = subprocess.run(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=repo, capture_output=True).stdout.decode()
    return [ln[3:] for ln in out.splitlines() if ln]


def covered(path, declared):
    return any(path == d or path.startswith(d.rstrip("/") + "/") for d in declared)


def commit(repo, message, declared):
    stray = [p for p in dirty(repo) if not covered(p, declared)]
    if stray:
        return 2, "REFUSED: undeclared changes present -- %s" % stray[:8]
    subprocess.run(["git", "add", "--", *declared], cwd=repo, check=True)
    r = subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip() or "committed"


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3 or a[0] != "-m":
        sys.exit(__doc__)
    code, msg = commit(".", a[1], a[2:])
    print(msg)
    sys.exit(code)
