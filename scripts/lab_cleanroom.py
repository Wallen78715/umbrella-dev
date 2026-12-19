#!/usr/bin/env python3
"""CLEAN-ROOM GENERATOR + PORTABILITY ATTACKER (§110-§113). New temporary environment -> candidate restored from a bundle
of HEAD -> every source hash verified against the commit -> the gate run WITHOUT the real product artefacts -> the lab
planted faults run -> the suite run under a hostile environment matrix -> evidence captured with the environment
fingerprint -> environment destroyed. Writes evidence/lab-cleanroom.json; progress in $UMBRELLA2_PROGRESS or the system temp dir."""
import hashlib, json, os, platform, shutil, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.environ.get("UMBRELLA2_PROGRESS") or os.path.join(tempfile.gettempdir(), "umbrella2-cleanroom.progress")

def note(s):
    os.makedirs(os.path.dirname(P), exist_ok=True)
    with open(P, "w") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%SZ", time.gmtime()), s))

def sh(cmd, cwd, env=None, timeout=1200):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    tail = (p.stderr or p.stdout).strip().splitlines()[-1:] if (p.stderr or p.stdout).strip() else [""]
    return p.returncode, tail[0][:120]

def main():
    t0 = time.time(); note("start")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    room = tempfile.mkdtemp(prefix="u2-cleanroom-")
    bundle = os.path.join(room, "candidate.bundle")
    subprocess.run(["git", "bundle", "create", "-q", bundle, "--all"], cwd=ROOT, check=True)
    subprocess.run(["git", "clone", "-q", bundle, os.path.join(room, "repo")], check=True)
    repo = os.path.join(room, "repo")
    subprocess.run(["git", "checkout", "-q", head], cwd=repo, check=True)
    ev = {"record": "UMBRELLA 2 CLEAN ROOM (§110) + PORTABILITY ATTACKER (§111)", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "head": head, "tree": tree,
          "environment": {"os": platform.platform(), "python": platform.python_version(), "machine": platform.machine(), "tz": os.environ.get("TZ", "unset"), "lang": os.environ.get("LANG", "unset")},
          "roomHasRealArtefacts": os.path.exists(os.path.join(os.path.dirname(room), "frozen-systems"))}
    ev["identity"] = {"cloneHead": subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip(), "cloneTree": subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=repo, capture_output=True, text=True).stdout.strip()}
    ev["identity"]["matches"] = ev["identity"]["cloneHead"] == head and ev["identity"]["cloneTree"] == tree
    mism = []
    for dp, _, fs in os.walk(os.path.join(repo, "umbrella")):
        for f in fs:
            if f.endswith(".py"):
                rel = os.path.relpath(os.path.join(dp, f), repo)
                a = hashlib.sha256(open(os.path.join(repo, rel), "rb").read()).hexdigest(); b = hashlib.sha256(subprocess.run(["git", "show", "%s:%s" % (head, rel)], cwd=ROOT, capture_output=True).stdout).hexdigest()
                if a != b: mism.append(rel)
    ev["sourceHashes"] = {"checked": "every umbrella/**/*.py against the commit", "mismatches": mism}
    base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": room, "PYTHONPATH": repo, "UMBRELLA_WORKSPACE": os.path.join(room, "nowhere"), "PYTHONDONTWRITEBYTECODE": "1"}
    def failing(cwd, env, cmd):
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=1200)
        import re
        return p.returncode, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\S+)", p.stderr, re.M)))[:12], ((p.stderr or "").strip().splitlines() or [""])[-1][:120]
    note("gate: suite without artefacts"); rc, tail = sh([sys.executable, "-B", "-W", "error::ResourceWarning", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"], repo, base_env); ev["gate"] = {"suiteWithoutArtefacts": {"exit": rc, "tail": tail}}
    note("gate: lab faults"); rc, tail = sh([sys.executable, "-B", "scripts/lab_faults.py"], repo, dict(base_env, UMBRELLA2_LAB_FAULTS_OUT=os.path.join(room, "lab-faults-in-room.json"))); ev["gate"]["labFaults"] = {"exit": rc, "tail": tail}
    ev["evidenceUntouched"] = subprocess.run(["git", "status", "--porcelain", "evidence"], cwd=repo, capture_output=True, text=True).stdout.strip() == ""   # the room never rewrites the evidence it tests
    variants = {"env-cleared": {"PATH": base_env["PATH"], "PYTHONPATH": repo, "UMBRELLA_WORKSPACE": base_env["UMBRELLA_WORKSPACE"]},
                "tz-changed": dict(base_env, TZ="Pacific/Kiritimati"), "locale-C": dict(base_env, LANG="C", LC_ALL="C"), "cwd-elsewhere": base_env}
    ev["portability"] = {}
    for name, env in variants.items():
        note("portability: " + name)
        cwd = repo if name != "cwd-elsewhere" else tempfile.mkdtemp(prefix="u2-elsewhere-")
        cmd = [sys.executable, "-B", "-m", "unittest", "discover", "-s", os.path.join(repo, "tests"), "-t", os.path.join(repo, "tests"), "-p", "test_*.py"]   # the inherited suite's own discovery form
        rc, names, tail = failing(cwd, env, cmd); ev["portability"][name] = {"exit": rc, "failing": names, "tail": tail, "cwd": "repository" if cwd == repo else "a directory outside the repository"}
    ev["notAttacked"] = ["read-only filesystem", "missing /tmp", "alternate ports (no ports are used)", "isolated network (no network is used)", "another OS: Linux-only"]
    ev["seconds"] = round(time.time() - t0, 1)
    shutil.rmtree(room, ignore_errors=True); ev["roomDestroyed"] = not os.path.exists(room)
    sys.path.insert(0, ROOT)
    from umbrella.lab.attest.signing import sign
    json.dump(sign(ev), open(os.path.join(ROOT, "evidence", "lab-cleanroom.json"), "w"), indent=1)
    note("DONE")

if __name__ == "__main__":
    main()
