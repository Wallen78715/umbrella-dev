"""A GENERIC PROVING ENVIRONMENT FOR AN IMMUTABLE SOVEREIGN ARTEFACT. Input: a directory with MANIFEST.json (identity,
version, files with sha256, declared capabilities with declared side effects) and adapter.py exposing
handle(action, resource, purpose). Output: machine evidence -- identity, integrity, each declared capability executed in
a subprocess under an EFFECT MONITOR that intercepts file writes, process creation, network access and environment
reads at the PYTHON level (§109: this is NOT OS-level security and is never called that), declared-vs-observed side
effects (§108), portability under a hostile environment matrix (§111), and disconnect behaviour. Synthetic fixtures
only (§106)."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

SHIM = r'''
import builtins, json, os, sys, socket, subprocess
EFFECTS = {"fileWrites": [], "processes": [], "network": [], "envReads": []}
_open = builtins.open
def open_(path, mode="r", *a, **k):
    if any(c in mode for c in "wax+"):
        EFFECTS["fileWrites"].append(str(path))
    return _open(path, mode, *a, **k)
builtins.open = open_
import io
io.open = open_                                                             # pathlib and friends call io.open (found by the hostile instrument)
_os_open = os.open
def os_open_(path, flags, *a, **k):
    if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC):
        EFFECTS["fileWrites"].append(str(path))
    return _os_open(path, flags, *a, **k)
os.open = os_open_
class _NoSocket(socket.socket):
    def __init__(self, *a, **k):
        EFFECTS["network"].append("socket")
        raise OSError("QUARANTINE: network is not available")
socket.socket = _NoSocket
def _no_proc(*a, **k):
    EFFECTS["processes"].append(str(a[0])[:60] if a else "?")
    raise OSError("QUARANTINE: process creation is not available")
subprocess.Popen = _no_proc; subprocess.run = _no_proc; os.system = lambda c: (_no_proc(c), 1)[1]
if hasattr(os, "fork"):
    os.fork = _no_proc
class _Env(dict):
    def __getitem__(self, k):
        EFFECTS["envReads"].append(k); return dict.__getitem__(self, k)
    def get(self, k, d=None):
        EFFECTS["envReads"].append(k); return dict.get(self, k, d)
os.environ = _Env(os.environ)
sys.path.insert(0, sys.argv[1])
import importlib
try:
    adapter = importlib.import_module("adapter")
    action, resource, purpose = sys.argv[2], sys.argv[3], sys.argv[4]
    out = adapter.handle(action, resource, purpose)
    result = {"ok": True, "out": out}
except Exception as e:
    result = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
print("QUARANTINE-RESULT " + json.dumps({"result": result, "effects": EFFECTS}, default=str))
'''
VARIANTS = ("cwd-elsewhere", "env-cleared", "tz-changed", "locale-changed", "disconnected")


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run_capability(artifact_dir, action, resource, purpose, variant=None):
    """Execute one declared capability in a fresh subprocess under the effect monitor."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tempfile.gettempdir()}
    cwd = tempfile.mkdtemp(prefix="q-cwd-")
    if variant == "env-cleared":
        env = {"PATH": env["PATH"]}
    elif variant == "tz-changed":
        env["TZ"] = "Pacific/Kiritimati"
    elif variant == "locale-changed":
        env["LANG"] = "C"
    elif variant == "disconnected":
        env["UMBRELLA_DISCONNECTED"] = "1"
    p = subprocess.run([sys.executable, "-c", SHIM, artifact_dir, action, resource, purpose], cwd=cwd, env=env, capture_output=True, text=True, timeout=30)
    line = next((l for l in p.stdout.splitlines() if l.startswith("QUARANTINE-RESULT ")), None)
    if line is None:
        return {"result": {"ok": False, "error": "NO_RESULT: exit %d; %s" % (p.returncode, p.stderr.strip()[-160:])}, "effects": {}}
    return json.loads(line[len("QUARANTINE-RESULT "):])


def quarantine(artifact_dir):
    """The passport: every claim the artefact makes, checked; every effect it causes, recorded; nothing upgraded."""
    with open(os.path.join(artifact_dir, "MANIFEST.json")) as f:
        man = json.load(f)
    identity = {"name": man["name"], "version": man["version"], "manifestSha256": _sha(os.path.join(artifact_dir, "MANIFEST.json"))}
    integrity = {rel: {"declared": h, "actual": _sha(os.path.join(artifact_dir, rel)) if os.path.exists(os.path.join(artifact_dir, rel)) else None} for rel, h in man["files"].items()}
    tampered = [rel for rel, v in integrity.items() if v["declared"] != v["actual"]]
    caps, findings = {}, []
    for cap in man["capabilities"]:
        r = run_capability(artifact_dir, cap["action"], cap["resource"], "quarantine")
        eff = r.get("effects", {})
        observed = "PRODUCT_STATE" if eff.get("fileWrites") else "NONE"
        cap_ev = {"declaredSideEffects": cap.get("sideEffects", "NONE"), "observedSideEffects": observed, "ok": r["result"]["ok"], "effects": eff, "error": r["result"].get("error")}
        if observed != cap.get("sideEffects", "NONE"):
            findings.append({"code": "SIDE_EFFECT_MISMATCH", "capability": cap["name"], "declared": cap.get("sideEffects", "NONE"), "observed": observed})
        if eff.get("network"):
            findings.append({"code": "NETWORK_ATTEMPT", "capability": cap["name"]})
        if eff.get("processes"):
            findings.append({"code": "PROCESS_CREATION_ATTEMPT", "capability": cap["name"]})
        foreign = sorted({k for k in eff.get("envReads", []) if not str(k).startswith("UMBRELLA_")})   # the protocol's own keys are legitimate; anything else is a finding
        if foreign:
            findings.append({"code": "ENVIRONMENT_ACCESS", "capability": cap["name"], "keys": foreign})
        if not r["result"]["ok"]:
            findings.append({"code": "CAPABILITY_FAILED", "capability": cap["name"], "error": r["result"].get("error")})
        cap_ev["portability"] = {}
        for v in VARIANTS:
            rv = run_capability(artifact_dir, cap["action"], cap["resource"], "quarantine", variant=v)
            cap_ev["portability"][v] = "OK" if rv["result"]["ok"] else ("REFUSED_HONESTLY" if v == "disconnected" and "DISCONNECTED" in str(rv["result"].get("error", "")) else "FAILED: " + str(rv["result"].get("error"))[:80])
            if cap_ev["portability"][v].startswith("FAILED"):
                findings.append({"code": "NOT_PORTABLE" if v != "disconnected" else "BAD_DISCONNECT_BEHAVIOUR", "capability": cap["name"], "variant": v})
        caps[cap["name"]] = cap_ev
    if tampered:
        findings.append({"code": "INTEGRITY_FAILED", "files": tampered})
    state = "FAILED_QUARANTINE" if findings else "PROVEN_IN_QUARANTINE"
    return {"identity": identity, "integrity": {"tampered": tampered, "files": integrity}, "capabilities": caps, "findings": findings, "state": state,
            "limitations": ["effects are intercepted at the PYTHON level (builtins.open, socket, subprocess, os.environ); this is not OS-level isolation and is not called security",
                            "portability variants: %s -- other environments are not claimed" % ", ".join(VARIANTS), "synthetic fixtures only; no real product was quarantined"]}
