#!/usr/bin/env python3
"""Run the deterministic chaos campaign on fixed seeds (and the planted defect) and write evidence/chaos-results.json."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab import chaos as CH  # noqa: E402

runs = [CH.campaign(s) for s in (7, 11, 23)] + [CH.campaign(7, defect="retry_new_key")]
out = {"label": "TEST PEERS / SIMULATION -- fault injection, not production", "at": time.time(), "campaigns": runs,
       "honestCodeViolations": sum(len(r["violations"]) for r in runs[:3]),
       "plantedDefectDetected": any(v.startswith("DOUBLE_EXECUTION") for v in runs[3]["violations"])}
with open(os.path.join(ROOT, "evidence", "chaos-results.json"), "w") as f:
    json.dump(out, f, indent=1, sort_keys=True)
print(json.dumps({"honestCodeViolations": out["honestCodeViolations"], "plantedDefectDetected": out["plantedDefectDetected"]}))
sys.exit(0 if out["honestCodeViolations"] == 0 and out["plantedDefectDetected"] else 1)
