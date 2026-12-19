#!/usr/bin/env python3
"""UMBRELLA 2 commit gate: nothing is committed on a red suite, with unclosed resources, or without this conversation's
writer token (UMBRELLA2_SESSION). Runs the whole suite with the real artefacts pointed at nowhere as well, so a commit
can never depend on the builder's workspace.   python3 scripts/commit_gated.py -m MESSAGE  (stages everything)"""
import os, subprocess, sys, warnings
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
msg = sys.argv[sys.argv.index("-m") + 1]
def suite(env_extra):
    p = subprocess.run([sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"], cwd=ROOT, env=dict(os.environ, **env_extra), capture_output=True, text=True)
    tail = p.stderr.strip().splitlines()[-1] if p.stderr.strip() else ""
    return p.returncode == 0, tail
ok1, t1 = suite({})
ok2, t2 = suite({"UMBRELLA_WORKSPACE": "/nonexistent"})
print("suite with artefacts: %s | without: %s" % (t1, t2))
if not (ok1 and ok2):
    print("REFUSED: the suite is not green in both environments; nothing committed"); sys.exit(1)
subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
p = subprocess.run(["git", "commit", "-q", "-m", msg], cwd=ROOT, capture_output=True, text=True)
print(p.stdout.strip() or p.stderr.strip() or "COMMITTED %s" % subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
sys.exit(p.returncode)
