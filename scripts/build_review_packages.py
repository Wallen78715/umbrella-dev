#!/usr/bin/env python3
"""Build PACKAGE A (blind first pass) and PACKAGE B (post-review reconciliation) for a candidate tag, and CHECK the
split mechanically: A carries no builder pointer, finding or evidence; B carries them; neither names a stale candidate.
Usage: build_review_packages.py <repo> <tag> <tested-commit> <mind-bundle> <wbx-bundle> <out-dir>"""
import hashlib, json, os, re, shutil, subprocess, sys, zipfile

WEAK_MARKERS = ("The in-process trust boundary", "A stalled", "The revocation race", "Canonicalization",
                "Replay across restarts", "Shadowed guards", "Test specificity", "Key and file handling",
                "The frozen-identity checks", "truth law", "Gates the machine may not open", "Registry honesty")
STALE = ("umbrella-07", "7af3823", "95b2488")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def build(repo, tag, tested, mind, wbx, out):
    g = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, check=True).stdout
    A, B = os.path.join(out, "UMBRELLA-REVIEW-PACKAGE-A"), os.path.join(out, "UMBRELLA-REVIEW-PACKAGE-B")
    for d in (A, B):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(A, "inputs"))
    os.makedirs(os.path.join(B, "builder-evidence"))
    subprocess.run(["git", "bundle", "create", "-q", os.path.join(A, "inputs", "umbrella-orchestrator.bundle"), "--all"],
                   cwd=repo, check=True)
    shutil.copy(mind, os.path.join(A, "inputs", "MIND-MASTER.bundle"))
    shutil.copy(wbx, os.path.join(A, "inputs", "whiteboxx-pre-external-01.bundle"))
    for f in ("CONTRACT.md", "BLINDNESS.md", "RESULT-TEMPLATE.md", "reproduce.sh"):
        shutil.copy(os.path.join(repo, "docs", "review", "package-a", f), A)
    os.chmod(os.path.join(A, "reproduce.sh"), 0o755)
    with open(os.path.join(A, "SHA256SUMS"), "w") as f:
        for n in ("umbrella-orchestrator.bundle", "MIND-MASTER.bundle", "whiteboxx-pre-external-01.bundle"):
            f.write("%s  %s\n" % (sha(os.path.join(A, "inputs", n)), n))
    ident = {"tag": tag, "commit": g("rev-parse", tag + "^{commit}").strip(), "tree": g("rev-parse", tag + "^{tree}").strip(),
             "testedCode": tested}
    json.dump(ident, open(os.path.join(A, "CANDIDATE-IDENTITY.json"), "w"), indent=1)
    open(os.path.join(A, "README.txt"), "w").write(
        "UMBRELLA INDEPENDENT REVIEW -- PACKAGE A (blind first pass) for %s\n1. Read BLINDNESS.md, then CONTRACT.md.\n"
        "2. ./reproduce.sh quick   3. Attack the contract; write your report with RESULT-TEMPLATE.md.\n"
        "4. ./reproduce.sh full    5. Then ask for Package B and reconcile.\n"
        "Needs git, Python 3.12 and the Python package `cryptography`. No network access needed.\n" % tag)
    for f in ("RECONCILIATION.md", "SUSPECTED-WEAKNESSES.md"):
        shutil.copy(os.path.join(repo, "docs", "review", "package-b", f), B)
    for f in ("evidence/gate-results.json", "evidence/mutation-results.json", "evidence/reachability-results.json",
              "evidence/cleanroom-record.json", "evidence/kernel-requalification.json", "UMBRELLA-FINDINGS.md",
              "evidence/experiments/wbx-kernel-mutants.json"):
        open(os.path.join(B, "builder-evidence", os.path.basename(f)), "w").write(g("show", "%s:%s" % (tag, f)))
    return A, B, ident


def check(A, B):
    """Every way the split could leak or be stale. Empty list means the split holds."""
    v = []
    text = lambda root: {os.path.relpath(os.path.join(d, f), root): open(os.path.join(d, f), errors="ignore").read()
                         for d, _, fs in os.walk(root) for f in fs if not f.endswith(".bundle")}
    ta, tb = text(A), text(B)
    for name in ta:
        if re.search(r"builder-evidence|SUSPECTED-WEAKNESSES|UMBRELLA-FINDINGS", name):
            v.append("A carries builder material: %s" % name)
    for name, body in ta.items():
        for m in WEAK_MARKERS:
            if m in body:
                v.append("A reveals a suspected weak point (%r) in %s" % (m, name))
        if re.search(r"\bF-U\d+", body):
            v.append("A cites builder findings in %s" % name)
    for m in WEAK_MARKERS[:9]:
        if not any(m in b for b in tb.values()):
            v.append("B is missing the suspected weak point %r" % m)
    for pkg, t in (("A", ta), ("B", tb)):
        for name, body in t.items():
            if name.startswith("builder-evidence/"):
                continue        # verbatim history from the candidate tag: §067 forbids rewriting it (checked below)
            for s in STALE:
                if s in body:
                    v.append("%s names a stale candidate (%s) in %s" % (pkg, s, name))
    return v


def check_history_is_verbatim(B, repo, tag):
    """B's builder evidence must be EXACTLY what the candidate tag holds -- neither edited nor stale-scrubbed."""
    v = []
    for f, src in (("UMBRELLA-FINDINGS.md", "UMBRELLA-FINDINGS.md"), ("gate-results.json", "evidence/gate-results.json"),
                   ("mutation-results.json", "evidence/mutation-results.json")):
        tagged = subprocess.run(["git", "show", "%s:%s" % (tag, src)], cwd=repo, capture_output=True, text=True).stdout
        if open(os.path.join(B, "builder-evidence", f)).read() != tagged:
            v.append("B's %s differs from the candidate's own record" % f)
    return v


if __name__ == "__main__":
    repo, tag, tested, mind, wbx, out = sys.argv[1:7]
    A, B, ident = build(repo, tag, tested, mind, wbx, out)
    problems = check(A, B) + check_history_is_verbatim(B, repo, tag)
    for pkg in (A, B):
        with zipfile.ZipFile(pkg + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
            for d, _, fs in os.walk(pkg):
                for f in fs:
                    z.write(os.path.join(d, f), os.path.relpath(os.path.join(d, f), out))
    print(json.dumps({"candidate": ident, "splitProblems": problems,
                      "packages": {os.path.basename(p) + ".zip": sha(p + ".zip")[:16] for p in (A, B)}}, indent=1))
    sys.exit(1 if problems else 0)
