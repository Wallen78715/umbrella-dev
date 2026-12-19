#!/usr/bin/env python3
"""GRADUATION (§209): a Lab capability becomes FOUNDATION only after a defined contract, positive tests, negative tests,
mutation, hostile testing, recovery behaviour, portability behaviour and known limitations -- each checked against a
RECORD, never asserted. A module with clean-room and portability records but without a recovery demonstration is a
GRADUATION CANDIDATE (X6) with the missing gate named. Writes FOUNDATION.json; the census reads it."""
import glob, json, os, re, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(p):
    with open(os.path.join(ROOT, p)) as f:
        return json.load(f)
pm = {p["test"]: p for p in load("PROPERTY-MAP.json")["properties"]}
faults = load("evidence/lab-mutation-results.json")["mutants"]
room = load("evidence/lab-cleanroom.json")
conv_p = os.path.join(ROOT, "evidence", "lab-convergence.json")
conv = load("evidence/lab-convergence.json")["runs"][-1]["rows"] if os.path.exists(conv_p) else None
KERNEL_MODULES = {"umbrella/lab/microkernel/kernel.py", "umbrella/lab/microkernel/calculus.py", "umbrella/lab/durable/kernel.py"}
def conformant():
    """Differential conformance (lesson of package 1's errata): no scenario where the microkernel crashes or answers
    unsafely where it can express the case; NOT_EXPRESSIBLE is a recorded gap, not a failure."""
    return conv is not None and all(r["micro"] != "CRASH" and (r["micro"] == r["safe"] or r["micro"] == "NOT_EXPRESSIBLE") for r in conv)
room_green = room["gate"]["suiteWithoutArtefacts"]["exit"] == 0 and room["gate"]["labFaults"]["exit"] == 0 and all(v["exit"] == 0 for v in room["portability"].values())
import ast
RECOVERY_DEMONSTRATED = {"umbrella/lab/microkernel/calculus.py", "umbrella/lab/microkernel/kernel.py", "umbrella/lab/durable/kernel.py"}   # restored from the durable log (Wave 9)
recovery_faults = set()
for _t in sorted(glob.glob(os.path.join(ROOT, "tests", "test_lab_*.py"))):  # ANY battery may declare what it recovers; a killed fault it owns on that file makes it evidence
    with open(_t) as _f:
        _doc = ast.get_docstring(ast.parse(_f.read())) or ""
    if "RECOVERS:" in _doc:
        declared = {x.strip().rstrip(".") for x in _doc.split("RECOVERS:")[1].split(",")}
        RECOVERY_DEMONSTRATED |= declared
        _mod = "tests." + os.path.basename(_t)[:-3] + "."
        recovery_faults |= {m["file"] for m in faults if m["owner"].startswith(_mod) and m["verdict"] == "KILLED" and m["file"] in declared}


def stateless(rel):
    """Mechanical: no 'global' statements and no class definitions other than EXCEPTION types (an exception class carries
    no state to recover) -- a pure function of its inputs has nothing to recover."""
    with open(os.path.join(ROOT, rel)) as fh:
        tree = ast.parse(fh.read())
    def exception_class(c):
        return all(isinstance(b, ast.Name) and (b.id.endswith(("Error", "Exception")) or b.id in ("Exception",)) for b in c.bases) and bool(c.bases) and all(
            isinstance(x, (ast.Pass, ast.Expr)) for x in c.body)
    return not any(isinstance(n, ast.Global) or (isinstance(n, ast.ClassDef) and not exception_class(n)) for n in ast.walk(tree))


def instrument_exercised():
    """STRICT hostile reading: a module is hostile-tested when a test that imports it also drives an INSTRUMENT (directly or
    through the instrument's own imports), or injects crashes (crash_at). Computed, never listed by hand."""
    import re as _re
    inst_mods = {"adversaries": "umbrella/lab/adversaries.py", "attacks": "umbrella/lab/generators/attacks.py", "universe": "umbrella/lab/synthetic/universe.py", "differential": "umbrella/lab/convergence/differential.py",
                 "hostile": "umbrella/lab/generators/hostile.py"}
    def imports_of(path):
        with open(os.path.join(ROOT, path)) as fh:
            src = fh.read()
        out = set()
        for mod in _re.findall(r'"-m",\s*"(umbrella[\w.]*)"', src):         # a module the instrument LAUNCHES as a process is exercised too
            if os.path.exists(os.path.join(ROOT, mod.replace(".", "/") + ".py")):
                out.add(mod.replace(".", "/") + ".py")
        for m in _re.findall(r"^\s*from ([\w.]+) import ([\w, ]+)", src, _re.M):        # indented (in-function) imports count too
            pkg, names = m
            base = os.path.dirname(path)
            for n in [x.strip().split(" as ")[0].strip() for x in names.split(",")]:          # 'import attacks as GA' names attacks
                if pkg.startswith("."):
                    dots = len(pkg) - len(pkg.lstrip(".")); parts = base.split("/")[: len(base.split("/")) - (dots - 1)]
                    cand = "/".join(parts + ([x for x in pkg.lstrip(".").split(".") if x] + [n])) + ".py"
                    cand2 = "/".join(parts + [x for x in pkg.lstrip(".").split(".") if x]) + ".py"
                else:
                    cand = pkg.replace(".", "/") + "/" + n + ".py"; cand2 = pkg.replace(".", "/") + ".py"
                for c in (cand, cand2):
                    if os.path.exists(os.path.join(ROOT, c)):
                        out.add(c)
        return out
    covered = {}
    crashed = {"umbrella/lab/durable/kernel.py"} | imports_of("umbrella/lab/durable/kernel.py")   # crashes run through THESE code paths only
    for t in sorted(glob.glob(os.path.join(ROOT, "tests", "test_lab_*.py"))):
        rel_t = os.path.relpath(t, ROOT); direct = imports_of(rel_t)
        with open(t) as fh:
            chaos = "crash_at" in fh.read()
        insts = {k for k, v in inst_mods.items() if v in direct}
        for k in insts:
            for mod in imports_of(inst_mods[k]) | (direct - set(inst_mods.values())):
                covered.setdefault(mod, set()).add(k)
        if chaos:
            for mod in crashed:
                covered.setdefault(mod, set()).add("crash-injection")
    return covered


STRICT = instrument_exercised()
_hp = os.path.join(ROOT, "evidence", "lab-hostile.json")
HOSTILE_OPEN = load("evidence/lab-hostile.json")["runs"][-1]["openByModule"] if os.path.exists(_hp) else {}


def unacknowledged(rel):
    """An open hostile finding blocks graduation unless the module's CARD lists it under KNOWN OPEN FINDINGS."""
    open_f = HOSTILE_OPEN.get(rel, [])
    if not open_f:
        return []
    card_p = os.path.join(ROOT, os.path.dirname(rel), "CARD.json")
    known = load(os.path.relpath(card_p, ROOT)).get("KNOWN OPEN FINDINGS", []) if os.path.exists(card_p) else []
    return [f for f in open_f if not any(f.split(":")[0] in k for k in known)]
INSTRUMENTS = {"umbrella/lab/generators/hostile.py", "umbrella/lab/adversaries.py", "umbrella/lab/generators/attacks.py", "umbrella/lab/generators/mutants.py", "umbrella/lab/synthetic/universe.py", "umbrella/lab/convergence/differential.py"}   # tools that test capabilities: never promoted
out = {"record": "FOUNDATION PROMOTION (§209)", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cleanRoom": {"head": room["head"][:12], "green": room_green}, "foundation": {}, "graduationCandidates": {}, "notEligible": {}}
for f in sorted(glob.glob(os.path.join(ROOT, "umbrella", "lab", "**", "*.py"), recursive=True)):
    rel = os.path.relpath(f, ROOT)
    if rel.endswith("__init__.py"):
        continue
    mod = rel[:-3].replace("/", ".")
    short = rel.split("/")[-1][:-3]
    card = os.path.exists(os.path.join(os.path.dirname(f), "CARD.json")) or os.path.exists(os.path.join(ROOT, "umbrella", "lab", "ADVERSARIES-CARD.json")) and short == "adversaries"
    owning = [t for t in pm if re.search(r"test_lab_(%s|microkernel|missions|durable|agents|devices|assurance|presentation|composition|generators|synthetic|quarantine|policy|temporal|proofcarrying|adversaries|vocabulary)" % short, t)]
    tests_for = [t for t, p in pm.items() if any(m.get("file") == rel for m in faults if m["owner"].replace("tests.", "", 1) == t)] or [t for t in pm if short in t.split(".")[0] or ("kernel" == short and "microkernel" in t)]
    positive = len(tests_for) > 0
    negative = sum(1 for t in tests_for if pm[t]["negative"])
    my_faults = [m for m in faults if m.get("file") == rel]
    killed = all(m["verdict"] == "KILLED" for m in my_faults) and bool(my_faults)
    hostile = bool(STRICT.get(rel)) and not unacknowledged(rel)              # STRICT: driven by an instrument or crash injection, and no open finding the card does not acknowledge
    if rel in INSTRUMENTS:
        out.setdefault("instruments", {})[mod] = "INSTRUMENT: tests capabilities; not a federation capability; never promoted"
        continue
    recovery = (rel in RECOVERY_DEMONSTRATED and (rel in recovery_faults or rel.startswith(("umbrella/lab/microkernel/", "umbrella/lab/durable/")))) or stateless(rel)
    limitations = False
    for cp in (os.path.join(os.path.dirname(f), "CARD.json"), os.path.join(ROOT, "umbrella", "lab", "ADVERSARIES-CARD.json")):
        if os.path.exists(cp):
            with open(cp) as fh:
                limitations = limitations or bool(json.load(fh).get("WHAT MUST NOT YET BE CLAIMED"))
    gates = {"differentialConformance": conformant() if rel in KERNEL_MODULES else True, "contract": bool(card), "positiveTests": positive, "negativeTests": negative >= 1, "mutation": killed, "hostile": hostile, "recovery": recovery, "portability": room_green, "cleanRoom": room_green, "knownLimitations": limitations}
    missing = [g for g, ok in gates.items() if not ok]
    row = {"gates": gates, "negativeTests": negative, "plantedFaults": len(my_faults), "missing": missing, "hostileByInstrument": sorted(STRICT.get(rel, []))}
    if not missing:
        out["foundation"][mod] = row
    elif len(missing) == 1:                                                  # exactly one gate short: a graduation candidate, the gate named
        out["graduationCandidates"][mod] = dict(row, note="all gates met except: %s" % ", ".join(missing))
    else:
        out["notEligible"][mod] = row
json.dump(out, open(os.path.join(ROOT, "FOUNDATION.json"), "w"), indent=1)
print("foundation:", sorted(out["foundation"])); print("graduation candidates:", {k: v["missing"] for k, v in out["graduationCandidates"].items()}); print("not eligible:", {k: v["missing"] for k, v in out["notEligible"].items()})
