#!/usr/bin/env python3
"""TEST-PROPERTY MAP (UMBRELLA 2 Wave 1, §159): which load-bearing properties have a positive test, a negative test, a
planted fault and reachability -- derived from test docstrings and the mutation/reachability records."""
import glob, json, os, re, sys, time, ast
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mut = json.load(open(os.path.join(ROOT, "evidence", "mutation-results.json"))).get("mutants", [])
_lab = os.path.join(ROOT, "evidence", "lab-mutation-results.json")
if os.path.exists(_lab):
    mut += [dict(m, owner=m["owner"].replace("tests.", "", 1)) for m in json.load(open(_lab)).get("mutants", [])]   # the lab record's owners, in the same key form
reach = json.load(open(os.path.join(ROOT, "evidence", "reachability-results.json"))).get("results", {})
owners = {}
for m in mut:
    owners.setdefault(m.get("owner", ""), []).append(m)
sys.path.insert(0, ROOT)
from umbrella.lab.assurance.negatives import classify_source   # negative BY ASSERTION, not by name (Grand Discovery 1, q5)
props = []
for f in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
    with open(f) as fh:
        src = fh.read()
    tree = ast.parse(src); mod = os.path.basename(f)[:-3]; neg = classify_source(src)
    for c in tree.body:
        if isinstance(c, ast.ClassDef):
            for n in c.body:
                if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                    doc = (ast.get_docstring(n) or "").split("\n")[0]
                    tid = "%s.%s.%s" % (mod, c.name, n.name)
                    faults = owners.get(tid, [])                                   # the record owns each fault at test-method granularity
                    props.append({"test": tid, "property": doc or n.name.replace("_", " "), "negative": neg.get("%s.%s" % (c.name, n.name), False), "negativeByNameOnly": bool(re.search(r"refus|reject|not|unknown|unavailable|stale|forged|replay", n.name)),
                                  "plantedFaultsOwnedByThisTest": len(faults), "killed": sum(1 for m in faults if m.get("verdict") == "KILLED")})
by_mod = {}
for p in props: by_mod.setdefault(p["test"].split(".")[0], []).append(p)
json.dump({"record": "TEST-PROPERTY MAP (derived)", "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tests": len(props), "negativeTests": sum(1 for p in props if p["negative"]),
           "testsOwningPlantedFaults": sum(1 for p in props if p["plantedFaultsOwnedByThisTest"]), "testsWithoutPlantedFaults": sum(1 for p in props if not p["plantedFaultsOwnedByThisTest"]),
           "modulesWithout": sorted(m for m in by_mod if not any(k.startswith(m + ".") for k in owners)), "properties": props},
          open(os.path.join(ROOT, "PROPERTY-MAP.json"), "w"), indent=1)
print("property map: %d tests, %d negative, %d tests own planted faults (%d faults), %d tests own none; test modules without any: %d" % (len(props), sum(1 for p in props if p["negative"]), sum(1 for p in props if p["plantedFaultsOwnedByThisTest"]), sum(p["plantedFaultsOwnedByThisTest"] for p in props), sum(1 for p in props if not p["plantedFaultsOwnedByThisTest"]), len([m for m in by_mod if not any(k.startswith(m + ".") for k in owners)])))
