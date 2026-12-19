"""ASSURANCE GRAPH: CLAIM -> TEST -> MUTANT -> EVIDENCE -> CANDIDATE, derived from the machine records only (test
methods and their docstrings, the planted-fault records, the fault-run evidence, the git tags). It answers 'which claims
have weak assurance?' by DIMENSIONS, never a score (§159, §080): positive test, negative test, planted faults, killed,
evidence present, evidence current, candidate-bound. A claim whose evidence disappears disappears from every
human-facing surface with it (§161); evidence older than the code it covers makes a claim STALE (§162)."""
import ast
import glob
import json
import os
import re
import subprocess
import time

NEGATIVE = re.compile(r"refus|reject|not_|never|unknown|unavailable|stale|forged|replay|illegal|cannot|without|misbound|hidden|kill", re.I)


import hashlib


def _reference(root, signers=None):
    """The candidate tag's content hashes -- trusted only if the reference record's signature verifies."""
    from ..attest import signing as SG
    signers = signers if signers is not None else SG.registry(root)
    p = os.path.join(root, "evidence", "candidate-file-sha256.json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        ref = json.load(f)
    return ref if SG.verify(ref, signers)[0] else None


def _authentic(root, path, record, ref, signers=None):
    """Lab records by signature; the inherited Track 2 record by its hash at the candidate tag (in the signed reference)."""
    from ..attest import signing as SG
    if os.path.basename(path) == "mutation-results.json":
        with open(path, "rb") as f:
            ok = ref is not None and hashlib.sha256(f.read()).hexdigest() == ref["files"].get("evidence/mutation-results.json")
        return ok, "AUTHENTICATED_BY_TAG" if ok else "INHERITED_RECORD_DOES_NOT_MATCH_THE_TAG"
    return SG.verify(record, signers if signers is not None else SG.registry(root))


def _current(root, fault, ref=None, inherited_tag="umbrella-track2-candidate-1"):
    """Is the evidence about the code as it is NOW? Lab records carry the mutated file's content hash; the inherited
    record (made at the candidate tag) is current while the file is unchanged since that tag."""
    f = fault.get("file")
    if not f:
        return False
    p = os.path.join(root, f)
    if not os.path.exists(p):
        return False
    with open(p, "rb") as fh:
        now_hash = hashlib.sha256(fh.read()).hexdigest()
    if fault.get("fileSha256"):
        return now_hash == fault["fileSha256"]
    return ref is not None and ref["files"].get(f) == now_hash            # content at the candidate tag, from the SIGNED reference


def build(root, fault_records=None, signers=None):
    fault_records = fault_records if fault_records is not None else [p for p in (os.path.join(root, "evidence", "mutation-results.json"), os.path.join(root, "evidence", "lab-mutation-results.json"), os.path.join(root, "evidence", "lab-inherited-recheck.json")) if os.path.exists(p)]
    faults, evidence_at, unauthenticated = {}, {}, []
    ref = _reference(root, signers)
    for p in fault_records:
        with open(p) as f:
            d = json.load(f)
        ok, why = _authentic(root, p, d, ref, signers)
        if not ok:
            unauthenticated.append({"record": os.path.basename(p), "why": why})          # its faults are not evidence
            continue
        at = d.get("at") or d.get("generatedAt") or ""
        for m in d.get("mutants", []):
            owner = m.get("owner", "").replace("tests.", "", 1)
            faults.setdefault(owner, []).append({"mutant": m.get("mutant") or m.get("name"), "verdict": m.get("verdict"), "record": os.path.basename(p), "file": m.get("file"), "fileSha256": m.get("fileSha256"),
                                                "current": _current(root, m, ref)})
            evidence_at[os.path.basename(p)] = at
    tag = subprocess.run(["git", "describe", "--tags", "--exact-match", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    candidate = tag or "UNFROZEN HEAD %s" % subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    claims = {}
    from .negatives import classify_source
    for f in sorted(glob.glob(os.path.join(root, "tests", "test_*.py"))):
        mod = os.path.basename(f)[:-3]
        with open(f) as fh:
            src = fh.read()
        tree = ast.parse(src); neg = classify_source(src)
        for c in tree.body:
            if isinstance(c, ast.ClassDef):
                for n in c.body:
                    if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                        tid = "%s.%s.%s" % (mod, c.name, n.name)
                        owned = faults.get(tid, [])
                        recs = {x["record"] for x in owned}
                        by_name = {}
                        for x in owned:                                     # a later re-check of the same fault supersedes the older record for currency
                            by_name[x["mutant"]] = x if (x["mutant"] not in by_name or x["current"]) else by_name[x["mutant"]]
                        killed_faults = [x for x in by_name.values() if x["verdict"] == "KILLED"]                     # a SURVIVED fault is not evidence (hostile instrument)
                        current = bool(killed_faults) and all(x["current"] for x in killed_faults)
                        dims = {"positiveTest": True, "negativeTest": neg.get("%s.%s" % (c.name, n.name), False), "plantedFaults": len(owned), "killed": sum(1 for x in owned if x["verdict"] == "KILLED"),
                                "evidencePresent": bool(killed_faults), "evidenceCurrent": current, "candidateBound": bool(tag) and bool(killed_faults)}
                        weak = [k for k, v in dims.items() if v in (False, 0)]
                        claims[tid] = {"claim": (ast.get_docstring(n) or n.name.replace("_", " ")).split("\n")[0], "test": tid, "mutants": [{k: v for k, v in x.items() if k != "fileSha256"} for x in owned],
                                       "evidence": sorted(recs), "candidate": candidate if killed_faults else None, "dimensions": dims, "weak": weak, "stale": bool(killed_faults) and not current}
    return {"candidate": candidate, "claims": claims, "unauthenticated": unauthenticated, "weakClaims": sorted(t for t, c in claims.items() if c["weak"]), "staleClaims": sorted(t for t, c in claims.items() if c["stale"]),
            "note": "dimensions, never a score; a claim without a planted fault is weak by that dimension, not wrong"}


def _t(text):
    try:
        return float(time.mktime(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))) - time.timezone
    except (TypeError, ValueError):
        return 0.0


def human_facing(graph):
    """What may be said to a human: only claims with present, current evidence. No evidence, no claim (§161)."""
    return {t: c["claim"] for t, c in graph["claims"].items() if c["dimensions"]["evidencePresent"] and not c["stale"]}


def weakest(graph, n=10):
    rank = sorted(graph["claims"].values(), key=lambda c: (-len(c["weak"]), c["test"]))
    return [{"test": c["test"], "claim": c["claim"][:80], "weak": c["weak"]} for c in rank[:n]]
