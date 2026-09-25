#!/usr/bin/env python3
"""DERIVED-DOCUMENT DRIFT (Founder ruling R-03-006; Order 02 §073): regenerate every derived document in a scratch
copy and compare byte-for-byte with what the repository holds. Any difference is DRIFT; a generator that fails is
GENERATOR_FAILED -- never "no drift". Writes evidence/derived-drift.json when run as a script."""
import hashlib, json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATORS = ["scripts/portfolio_experiments.py", "scripts/portfolio_knowledge.py"]
WATCHED = ["docs/portfolio", "docs/observatory/portfolio.html"]


def _files(base):
    out = {}
    for w in WATCHED:
        p = os.path.join(base, w)
        paths = [p] if os.path.isfile(p) else [os.path.join(dp, f) for dp, _, fs in os.walk(p) for f in fs]
        for fp in paths:
            with open(fp, "rb") as f:
                out[os.path.relpath(fp, base)] = hashlib.sha256(f.read()).hexdigest()
    return out


def verify(root=ROOT):
    work = tempfile.mkdtemp(prefix="derived-")
    try:
        copy = os.path.join(work, "r")
        shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", "quarantine"))
        problems = []
        for g in GENERATORS:
            r = subprocess.run([sys.executable, g], cwd=copy, capture_output=True, text=True)
            if r.returncode != 0:
                problems.append("GENERATOR_FAILED: %s (%s)" % (g, (r.stderr or r.stdout).strip()[-120:]))
        held, regen = _files(root), _files(copy)
        for rel in sorted(set(held) | set(regen)):
            if held.get(rel) != regen.get(rel):
                problems.append("DRIFT: %s %s" % (rel, "is not regenerated" if rel not in regen else
                                                  "is missing from the repository" if rel not in held else "differs from its sources"))
        return {"generators": GENERATORS, "watched": WATCHED, "compared": len(held), "problems": problems}
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    rep = verify()
    with open(os.path.join(ROOT, "evidence", "derived-drift.json"), "w") as f:
        json.dump(rep, f, indent=1, sort_keys=True)
    print(json.dumps({"compared": rep["compared"], "problems": rep["problems"]}))
    sys.exit(1 if rep["problems"] else 0)
