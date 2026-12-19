#!/usr/bin/env python3
"""Run the LAB planted faults: copy the tree, apply one fault, run its OWNING test only. KILLED = the owning test fails
with the fault applied and passes without it (control). Writes evidence/lab-mutation-results.json."""
import json, os, shutil, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests.mutation_lab import LAB_MUTANTS  # noqa: E402


def run_owner(tree, owner):
    """(passed, detector): which test failed, and HOW -- a FAIL is an assertion that caught the fault; an ERROR is a crash."""
    import re
    env = dict(os.environ, PYTHONPATH=tree, UMBRELLA_WORKSPACE="/nonexistent", PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", owner], cwd=tree, env=env, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return False, {"kind": "TIMEOUT", "test": owner, "exception": "timed out"}
    if p.returncode == 0:
        return True, None
    err = p.stderr
    fails, errors = re.findall(r"^FAIL: (\S+)", err, re.M), re.findall(r"^ERROR: (\S+)", err, re.M)
    excs = re.findall(r"^(\w+(?:Error|Exception|Exit|Interrupt)|AssertionError)\b.*$", err, re.M)
    kind = "ERROR" if errors else ("FAIL" if fails else "OTHER")
    return False, {"kind": kind, "test": (errors or fails or [owner])[0], "exception": (excs[0] if excs else err.strip().splitlines()[-1] if err.strip() else "?")[:120]}


def main():
    out, t0 = [], time.time()
    for name, f, edits, owner in LAB_MUTANTS:
        src = open(os.path.join(ROOT, f)).read()
        if any(src.count(a) != 1 for a, _ in edits):
            out.append({"mutant": name, "file": f, "owner": owner, "verdict": "NOT_APPLIED", "detail": "anchor does not occur exactly once"}); continue
        d = tempfile.mkdtemp(prefix="lab-")
        for name_ in ("umbrella", "tests", "evidence", "scripts", "founder-kit"):   # everything the assurance graph and the inherited faults refer to (scripts: the tag guard is owned code)
            shutil.copytree(os.path.join(ROOT, name_), os.path.join(d, name_), ignore=shutil.ignore_patterns("__pycache__"))
        control, _ = run_owner(d, owner)
        m = src
        for a, r in edits:
            m = m.replace(a, r)
        open(os.path.join(d, f), "w").write(m)
        passed, detector = run_owner(d, owner)
        shutil.rmtree(d, ignore_errors=True)
        import hashlib
        # CREDIT DISCIPLINE: FAULT -> TARGET PROPERTY -> INTENDED DETECTOR -> ACTUAL DETECTOR -> RESULT. Only an ASSERTION in the
        # intended owning test earns a kill; a crash (ERROR), a timeout or a failure elsewhere earns no credit.
        if not control:
            verdict = "CONTROL_RED"
        elif passed:
            verdict = "SURVIVED"
        elif detector["kind"] == "FAIL" and detector["test"].split(".")[-1] == owner.split(".")[-1]:
            verdict = "KILLED"
        else:
            verdict = "KILLED_BY_CRASH" if detector["kind"] in ("ERROR", "OTHER") else "NO_CREDIT_" + detector["kind"]
        out.append({"mutant": name, "file": f, "owner": owner, "verdict": verdict, "targetProperty": name.split(" ", 1)[1] if " " in name else name, "intendedDetector": owner,
                    "actualDetector": detector, "credited": verdict == "KILLED", "detail": "the intended test's assertion fails with the fault and passes without it" if verdict == "KILLED" else "",
                    "fileSha256": hashlib.sha256(src.encode()).hexdigest()})    # the content the evidence is about: staleness is a content question, not a clock question
    counts = {}
    for r in out: counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    from umbrella.lab.attest.signing import sign
    rec = sign({"record": "UMBRELLA 2 LAB planted faults", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - t0, 1), "counts": counts, "mutants": out})
    out_path = os.environ.get("UMBRELLA2_LAB_FAULTS_OUT") or os.path.join(ROOT, "evidence", "lab-mutation-results.json")   # a clean room writes elsewhere: it must not rewrite the evidence it tests
    json.dump(rec, open(out_path, "w"), indent=1)
    for r in out: print("%-9s %s" % (r["verdict"], r["mutant"]))
    print("counts:", counts)


if __name__ == "__main__":
    main()
