#!/usr/bin/env python3
"""FOUNDATION / FRONTIER / LAB CENSUS (UMBRELLA 2 §004, §006, §209). Every module gets an X-stage DERIVED from evidence:
tests that import it (positive), refusal tests (negative), planted faults that target it (mutation), the candidate's
hostile, recovery and clean-room records (inherited from umbrella-track2-candidate-1). Nothing is promoted to X7
FOUNDATION by this script: promotion is a deliberate act with its own record."""
import glob, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mut = json.load(open(os.path.join(ROOT, "evidence", "mutation-results.json")))
targets = {}
for m in mut.get("mutants", []):
    targets.setdefault(m.get("file", ""), []).append(m)
lab_path = os.path.join(ROOT, "evidence", "lab-mutation-results.json")
if os.path.exists(lab_path):                                                 # the LAB's own planted faults count too
    for m in json.load(open(lab_path)).get("mutants", []):
        targets.setdefault(m.get("file", ""), []).append(m)
tests = {f: open(f).read() for f in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))}
promoted = json.load(open(os.path.join(ROOT, "FOUNDATION.json")))["foundation"] if os.path.exists(os.path.join(ROOT, "FOUNDATION.json")) else {}
import subprocess
inherited = set(subprocess.run(["git", "ls-tree", "-r", "--name-only", "umbrella-track2-candidate-1"], cwd=ROOT, capture_output=True, text=True).stdout.split())   # covered by the candidate's records
rows = {}
for f in sorted(glob.glob(os.path.join(ROOT, "umbrella", "**", "*.py"), recursive=True)):
    rel = os.path.relpath(f, ROOT); mod = rel[:-3].replace("/", ".")
    if rel.endswith("__init__.py") or "__pycache__" in rel: continue
    short = mod.split(".")[-1]
    pos = [os.path.basename(t)[:-3] for t, s in tests.items() if re.search(r"\b(import|from)\s+.*\b%s\b" % re.escape(short), s)
           or re.search(r'"-m",\s*"%s"' % re.escape(mod), s)]                   # a module a test LAUNCHES as its own process is owned too (the two-process peer)
    neg = [t for t in pos if re.search(r"REFUSED|refuse|assertRaises|UNAVAILABLE|UNKNOWN", tests[os.path.join(ROOT, "tests", t + ".py")])]
    muts = targets.get(rel, [])
    killed = sum(1 for m in muts if m.get("verdict") == "KILLED")
    if mod in promoted: stage = "X7"
    elif pos and neg and muts and killed == len(muts): stage = "X6"      # graduation candidate: inherited hostile/recovery/clean-room records cover the candidate
    elif pos and muts: stage = "X5"
    elif pos and neg: stage = "X4"
    elif pos: stage = "X3"
    else: stage = "X3-UNTESTED (functional code without an owning test)"
    if rel not in inherited and stage == "X6":
        stage = "X5"                                                          # new since the candidate: no recovery/portability/clean-room record of its own yet
    rows[mod] = {"stage": stage, "tests": sorted(set(pos)), "negativeTests": sorted(set(neg)), "plantedFaults": len(muts), "killed": killed, "lab": rel.startswith("umbrella/lab/")}
counts = {}
for r in rows.values(): counts[r["stage"]] = counts.get(r["stage"], 0) + 1
json.dump({"record": "MATURITY CENSUS (derived)", "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "stages": {"X0": "IDEA", "X1": "CONTRACT", "X2": "SIMULATED", "X3": "FUNCTIONAL PROTOTYPE", "X4": "TESTED", "X5": "HOSTILE-TESTED", "X6": "GRADUATION CANDIDATE", "X7": "FOUNDATION"},
           "inheritedCandidateRecords": {"mutation": mut.get("counts"), "chaos": "evidence/chaos-results.json", "cleanroom": "evidence/cleanroom-record.json", "perf": "evidence/perf-track2.json"},
           "counts": counts, "modules": rows}, open(os.path.join(ROOT, "MATURITY-CENSUS.json"), "w"), indent=1)
print("maturity census:", counts)
