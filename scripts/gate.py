#!/usr/bin/env python3
"""UMBRELLA GATE -- runs the battery N times, checks both frozen systems before and after, and writes
evidence/gate-results.json. It may say PASS only if every run passed, the test count is identical across runs,
and both frozen checkouts are exactly their pinned identity afterwards."""
import json
import tempfile, os, re, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from harness import frozen_identity, MIND_ROOT, WBX_ROOT, CAPTAIN_ROOT  # noqa: E402
from umbrella import manifests as M  # noqa: E402

def run():
    p = subprocess.run([sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "-v", "test_umbrella", "test_mesh", "test_synergy", "test_federation", "test_portfolio", "test_captain", "test_work", "test_safety", "test_journeys", "test_knowledge", "test_lab", "test_founder_kit", "test_degraded", "test_intake", "test_cockpit", "test_policy", "test_packets", "test_content", "test_notech", "test_secrets", "test_writer", "test_derived", "test_founder_keys", "test_integrity", "test_core", "test_orchestra", "test_kernel", "test_mission", "test_control", "test_resilience", "test_phase8", "test_evidence", "test_recovery", "test_onboarding", "test_console", "test_compiler", "test_monitor", "test_chaos", "test_triad", "test_policy_compiler", "test_queue1", "test_signing", "test_offline_replay"],
                       cwd=os.path.join(ROOT, "tests"), capture_output=True, text=True, timeout=1800)
    lines = [l for l in p.stderr.splitlines() if re.search(r" \.\.\. (ok|FAIL|ERROR|skipped)", l)]
    ran = re.search(r"Ran (\d+) tests", p.stderr)
    return {"returncode": p.returncode, "ran": int(ran.group(1)) if ran else 0,
            "ok": sum(l.endswith("... ok") for l in lines), "result_lines": len(lines),
            "tail": p.stderr.strip().splitlines()[-1]}

runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
import shutil as _sh
_free = _sh.disk_usage(tempfile.gettempdir()).free
if _free < 2 * 1024 ** 3:                               # F-U89: refuse clearly instead of failing in a hundred places
    print("UMBRELLA GATE: REFUSED | only %.1f GB free in %s; free space before gating" % (_free / 1024 ** 3, tempfile.gettempdir()))
    sys.exit(2)
FROZEN = {"MIND": MIND_ROOT, "WHITEBOXX": WBX_ROOT, "CAPTAIN_MIND": CAPTAIN_ROOT}   # F-U64: every frozen system
from umbrella.integrity import stability as _S           # Track 2 §003: evidence against moving source is invalid
_OWN = ["evidence/gate-results.json"]
_START = _S.snapshot(ROOT, _OWN)
before = {s: frozen_identity(r) for s, r in FROZEN.items()}
results = [run() for _ in range(runs)]
after = {s: frozen_identity(r) for s, r in FROZEN.items()}
pins_ok = all((after[s]["commit"], after[s]["tree"]) == (M.get(s)["candidateIdentity"]["commit"],
              M.get(s)["candidateIdentity"]["tree"]) and after[s]["status"] == "" for s in after)
ok = (all(r["returncode"] == 0 and r["ok"] == r["ran"] == r["result_lines"] for r in results)
      and len({r["ran"] for r in results}) == 1 and before == after and pins_ok)
head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
_STAB = _S.compare(_START, _S.snapshot(ROOT, _OWN))
out = {"gate": _S.verdict(ok, _STAB), "sourceStability": _STAB, "umbrella_head_at_run": head, "runs": results,
       "frozen_before": before, "frozen_after": after, "frozen_unchanged": before == after and pins_ok,
       "at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())}
os.makedirs(os.path.join(ROOT, "evidence"), exist_ok=True)
with open(os.path.join(ROOT, "evidence", "gate-results.json"), "w") as f:
    json.dump(out, f, indent=1, sort_keys=True)
print("UMBRELLA GATE: %s | runs=%d tests=%s frozen_unchanged=%s" % (out["gate"], runs, results[0]["ran"],
                                                                     out["frozen_unchanged"]))
sys.exit(0 if _S.evidence_ok(ok, _STAB) else 1)
