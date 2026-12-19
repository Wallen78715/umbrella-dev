"""AUTOMATIC MUTANT GENERATOR (Frontier 31, §057-§058): guard statements are read out of a module's source and each is
inverted or skipped; the tests that import the module are run against every mutant. A KILL is credited only when the
unmutated run passes and the mutated run fails. Survivors are FINDINGS (a weak test or a meaningless mutant), reported
with the guard they targeted -- never hidden, never chased as a count."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

PATTERNS = [("skip-guard", re.compile(r"^(\s*)if (.+):\s*(#.*)?$"), lambda ind, cond: "%sif False:  # MUTANT skipped guard: %s" % (ind, cond)),
            ("invert-guard", re.compile(r"^(\s*)if (.+):\s*(#.*)?$"), lambda ind, cond: "%sif not (%s):  # MUTANT inverted guard" % (ind, cond))]


def guards(source):
    """(line number, indent, condition) for every 'if' that looks like a guard (compares, tests membership, or negates)."""
    out = []
    for i, line in enumerate(source.splitlines(), 1):
        m = re.match(r"^(\s*)(?:el)?if (.+):\s*(#.*)?$", line)
        if m and re.search(r"(==|!=|<=|>=|<|>| not | in |not\b)", m.group(2)) and not line.lstrip().startswith("elif"):
            out.append((i, m.group(1), m.group(2)))
    return out


def owning_tests(root, module_rel):
    short = os.path.splitext(os.path.basename(module_rel))[0]
    pkg = module_rel.replace("/", ".")[:-3]
    found = []
    for f in sorted(os.listdir(os.path.join(root, "tests"))):
        if f.startswith("test_") and f.endswith(".py"):
            with open(os.path.join(root, "tests", f)) as fh:
                s = fh.read()
            if (pkg in s or re.search(r"\b%s\b" % re.escape(short), s)) and f != "test_lab_generators.py":   # never the generator's own battery: recursion
                found.append("tests." + f[:-3])
    return found


def run(root, module_rel, limit=None, tests=None):
    with open(os.path.join(root, module_rel)) as f:
        src = f.read()
    tests = tests if tests is not None else owning_tests(root, module_rel)
    lines = src.splitlines()
    results = []
    d = tempfile.mkdtemp(prefix="automut-")                                  # ONE copy per module; only the mutated file is rewritten
    for name in ("umbrella", "tests"):
        shutil.copytree(os.path.join(root, name), os.path.join(d, name), ignore=shutil.ignore_patterns("__pycache__"))
    env = dict(os.environ, PYTHONPATH=d, UMBRELLA_WORKSPACE="/nonexistent", PYTHONDONTWRITEBYTECODE="1")   # a mutant written within the same second must never be served a stale .pyc
    run_tests = lambda: subprocess.run([sys.executable, "-B", "-m", "unittest"] + tests, cwd=d, env=env, capture_output=True, text=True, timeout=300).returncode == 0   # noqa: E731
    control = run_tests() if tests else False
    try:
        for kind, _, make in PATTERNS:
            for lineno, ind, cond in guards(src)[:limit]:
                mutated = list(lines); mutated[lineno - 1] = make(ind, cond)
                with open(os.path.join(d, module_rel), "w") as f:
                    f.write("\n".join(mutated) + "\n")
                killed = not run_tests()
                results.append({"kind": kind, "line": lineno, "guard": cond.strip(), "owningTests": tests, "verdict": "KILLED" if (control and killed) else ("CONTROL_RED" if not control else "SURVIVED")})
        with open(os.path.join(d, module_rel), "w") as f:
            f.write(src)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    survivors = [r for r in results if r["verdict"] == "SURVIVED"]
    return {"module": module_rel, "guards": len(guards(src)), "mutants": len(results), "killed": sum(1 for r in results if r["verdict"] == "KILLED"),
            "survivors": survivors, "findings": ["SURVIVOR line %d (%s): %s" % (r["line"], r["kind"], r["guard"]) for r in survivors], "results": results}
