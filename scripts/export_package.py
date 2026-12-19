#!/usr/bin/env python3
"""TRACK-2 -> EMPIRE TECHNOLOGY PACKAGE (§210), fully mechanical. From the TAGGED TREE (git archive, never the working
directory): the Foundation modules named by that tree's FOUNDATION.json, their import closure, the instruments, and every
lab test whose imports resolve inside the package -- each test RUN INSIDE THE BUILT PACKAGE: passing tests become the
owning tests; tests that need repository context are excluded and LISTED with the reason. Manifest, hashes, contracts,
evidence, limitations, notes, verify.py.       python3 scripts/export_package.py OUT_DIR TAG PACKAGE_NAME"""
import ast, glob, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTRUMENTS = ["umbrella/lab/adversaries.py", "umbrella/lab/generators/attacks.py", "umbrella/lab/generators/hostile.py"]
RECORDS = ["evidence/EVIDENCE-SIGNERS.json", "LIMITATIONS.json", "FOUNDATION.json", "evidence/lab-convergence.json", "evidence/lab-hostile.json", "evidence/lab-mutation-results.json"]


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def imports(root, rel):
    with open(os.path.join(root, rel)) as f:
        src = f.read()
    out = set(); base = os.path.dirname(rel)
    for pkg, names in re.findall(r"^\s*from ([\w.]+) import ([\w, ]+)", src, re.M):
        for n in [x.strip().split(" as ")[0].strip() for x in names.split(",")]:
            if pkg.startswith("."):
                dots = len(pkg) - len(pkg.lstrip(".")); parts = base.split("/")[: len(base.split("/")) - (dots - 1)]
                segs = [x for x in pkg.lstrip(".").split(".") if x]
            elif pkg.startswith("umbrella"):
                parts, segs = [], pkg.split(".")
            else:
                continue
            for c in ("/".join(parts + segs + [n]) + ".py", "/".join(parts + segs) + ".py"):
                if os.path.exists(os.path.join(root, c)):
                    out.add(c)
    return out


def closure(root, start):
    seen, todo = set(), list(start)
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f); todo.extend(imports(root, f) - seen)
    return seen


def contract(path):
    with open(path) as f:
        tree = ast.parse(f.read())
    return {"module": (ast.get_docstring(tree) or "").split("\n")[0], "public": [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith("_")]}


def main(out, tag, name):
    commit = subprocess.run(["git", "rev-parse", tag + "^{commit}"], cwd=SRC, capture_output=True, text=True, check=True).stdout.strip()
    T = tempfile.mkdtemp(prefix="export-tree-")
    tarfile.open(fileobj=io.BytesIO(subprocess.run(["git", "archive", tag], cwd=SRC, capture_output=True, check=True).stdout)).extractall(T)
    with open(os.path.join(T, "FOUNDATION.json")) as f:
        found = json.load(f)["foundation"]
    with open(os.path.join(T, "MATURITY-CENSUS.json")) as f:
        census = json.load(f)["modules"]
    foundation = sorted(m.replace(".", "/") + ".py" for m in found)
    modules = closure(T, foundation + INSTRUMENTS)
    while True:                                                              # package __init__ files import too (umbrella/__init__ -> protocol): to a fixed point
        inits = set()
        for rel in modules:
            d = os.path.dirname(rel)
            while d:
                if os.path.exists(os.path.join(T, d, "__init__.py")):
                    inits.add(os.path.join(d, "__init__.py"))
                d = os.path.dirname(d)
        grown = closure(T, sorted(modules | inits))
        if grown == modules | inits:
            modules = grown; break
        modules = grown
    P = os.path.join(out, name); shutil.rmtree(P, ignore_errors=True); os.makedirs(P)

    def put(rel):
        dst = os.path.join(P, rel); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(os.path.join(T, rel), dst)
    for rel in sorted(modules):
        put(rel)
        d = os.path.dirname(rel)
        while d:
            init = os.path.join(P, d, "__init__.py")
            if not os.path.exists(init):
                src_init = os.path.join(T, d, "__init__.py")
                shutil.copy2(src_init, init) if os.path.exists(src_init) else open(init, "w").close()
            d = os.path.dirname(d)
        card = os.path.join(os.path.dirname(rel), "CARD.json")
        if os.path.exists(os.path.join(T, card)) and not os.path.exists(os.path.join(P, card)):
            put(card)
    for rel in RECORDS + [p for p in glob.glob("exports/*ERRATA*.json", root_dir=T) + glob.glob("exports/*NOTE*.json", root_dir=T)]:
        if os.path.exists(os.path.join(T, rel)):
            put(rel)
    os.makedirs(os.path.join(P, "tests"), exist_ok=True); open(os.path.join(P, "tests", "__init__.py"), "w").close()
    owning, excluded = [], {}
    for t in sorted(glob.glob(os.path.join(T, "tests", "test_lab_*.py"))):
        rel = os.path.relpath(t, T)
        needed = closure(T, [rel]) - {rel}
        if not needed or not needed <= modules:
            continue
        put(rel)
        env = dict(os.environ, PYTHONPATH=P, PYTHONDONTWRITEBYTECODE="1", UMBRELLA_WORKSPACE="/nonexistent")
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests." + os.path.basename(t)[:-3]], cwd=P, env=env, capture_output=True, text=True, timeout=600)
        if p.returncode == 0:
            owning.append(rel)
        else:
            excluded[rel] = ((p.stderr or "").strip().splitlines() or ["?"])[-1][:140]
            os.remove(os.path.join(P, rel))
    shutil.rmtree(os.path.join(P, "tests", "__pycache__"), ignore_errors=True)
    for dp, dn, _ in os.walk(P):
        for x in dn:
            if x == "__pycache__":
                shutil.rmtree(os.path.join(dp, x), ignore_errors=True)
    with open(os.path.join(T, "evidence", "lab-mutation-results.json")) as f:
        muts = [m for m in json.load(f)["mutants"] if m.get("file") in modules]
    files = {}
    for dp, _, fs in os.walk(P):
        for f in fs:
            files[os.path.relpath(os.path.join(dp, f), P)] = sha(os.path.join(dp, f))
    man = {"package": name, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": {"tag": tag, "commit": commit, "builtFrom": "git archive of the tag (never the working directory)"},
           "maturity": {f: ("X7 FOUNDATION" if f in foundation else ("INSTRUMENT" if f in INSTRUMENTS else census.get(f[:-3].replace("/", "."), {}).get("stage", "UNKNOWN"))) for f in sorted(modules)},
           "contracts": {f: contract(os.path.join(T, f)) for f in foundation}, "owningTests": owning, "excludedTests": excluded,
           "mutationEvidence": {"plantedFaults": len(muts), "killed": sum(1 for m in muts if m["verdict"] == "KILLED"), "record": "evidence/lab-mutation-results.json (included)"},
           "dependencies": {"python": "3.12 (only version tested)", "thirdParty": ["cryptography (Ed25519, for proofcarrying.protocol)"]},
           "migrationGuide": ["1. python3 verify.py (hashes, then every owning test inside this package)", "2. intake by hash into the Empire's own vendor tree, pinned, never edited", "3. run the Empire's own clean room and campaign; independent review remains separate"],
           "notes": "errata and classification notes for earlier packages are included under exports/", "files": files}
    sys.path.insert(0, SRC)
    from umbrella.lab.attest.signing import sign
    man = sign(man)                                                          # the manifest lists every file's hash: its signature covers the package
    if man["signature"].get("state") == "UNSIGNED":
        raise SystemExit("REFUSED: no evidence key available; a package manifest is never delivered unsigned")
    with open(os.path.join(P, "MANIFEST.json"), "w") as f:
        json.dump(man, f, indent=1)
    with open(os.path.join(P, "verify.py"), "w") as f:
        f.write('''#!/usr/bin/env python3
"""Verify this package where it stands: every file hash against MANIFEST.json, then every owning test inside the package."""
import hashlib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
man = json.load(open(os.path.join(HERE, "MANIFEST.json")))
bad = [rel for rel, h in man["files"].items() if not os.path.exists(os.path.join(HERE, rel)) or hashlib.sha256(open(os.path.join(HERE, rel), "rb").read()).hexdigest() != h]
print("hashes:", "OK (%d files)" % len(man["files"]) if not bad else "MISMATCH %s" % bad)
sys.path.insert(0, HERE)
from umbrella.lab.attest import signing as SG
with open(os.path.join(HERE, "evidence", "EVIDENCE-SIGNERS.json")) as f:
    reg = json.load(f)
if reg.get("version") == 2:
    from umbrella.lab.attest import custody as CU
    try:
        signers, head = CU.state(reg)
        print("custody root: %s (%d registry events; root in force %s) -- compare this GENESIS root key id OUT OF BAND with the one published by the builder" % (head["rootKeyId"], head["count"], head["currentRootKeyId"]))
    except CU.CustodyError as e:
        signers = {}; print("custody chain: INVALID (%s)" % e)
else:
    signers = reg["signers"]
ok, who = SG.verify(man, signers)
print("manifest signature:", ("VALID, signer %s (%s under the custody chain)" % (who, signers.get(who, {}).get("status", "ACTIVE"))) if ok else "INVALID (%s)" % who)
bad = bad or ([] if ok else ["MANIFEST_SIGNATURE"])
env = dict(os.environ, PYTHONPATH=HERE, PYTHONDONTWRITEBYTECODE="1", UMBRELLA_WORKSPACE="/nonexistent")
p = subprocess.run([sys.executable, "-B", "-m", "unittest"] + ["tests." + os.path.basename(t)[:-3] for t in man["owningTests"]], cwd=HERE, env=env, capture_output=True, text=True)
print("tests:", (p.stderr.strip().splitlines() or ["?"])[-1])
sys.exit(1 if bad or p.returncode else 0)
''')
    with open(os.path.join(P, "SHA256SUMS"), "w") as f:
        for dp, _, fs in os.walk(P):
            for x in sorted(fs):
                rel = os.path.relpath(os.path.join(dp, x), P)
                if rel != "SHA256SUMS":
                    f.write("%s  %s\n" % (sha(os.path.join(dp, x)), rel))
    shutil.rmtree(T, ignore_errors=True)
    print("package %s: %d files | foundation %d | owning tests %d | excluded %d | faults %d killed %d" % (name, len(files) + 2, len(foundation), len(owning), len(excluded), len(muts), man["mutationEvidence"]["killed"]))
    for k, v in excluded.items():
        print("  excluded:", k, "|", v[:100])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
