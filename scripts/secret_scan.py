#!/usr/bin/env python3
"""Scan every tracked file, the evidence and the delivered outputs for secrets; write evidence/secret-scan.json.
Exit 1 if anything is found. The report never contains a secret."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab import secrets as S  # noqa: E402

tracked = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()   # new files are scanned BEFORE commit
report = S.scan(S.files_under(ROOT, tracked))
from umbrella import paths as _paths  # noqa: E402
outputs = _paths.outputs_dir()
if outputs and os.path.isdir(outputs):
    rels = [f for f in os.listdir(outputs) if os.path.isfile(os.path.join(outputs, f))]
    extra = S.scan(S.files_under(outputs, rels))
    report["findings"] += [dict(x, path="outputs/" + x["path"]) for x in extra["findings"]]
    report["count"] = len(report["findings"])
report["scanned"] = {"trackedFiles": len(tracked), "outputsDir": os.path.isdir(outputs)}
with open(os.path.join(ROOT, "evidence", "secret-scan.json"), "w") as f:
    json.dump(report, f, indent=1, sort_keys=True)
print(json.dumps({"findings": report["count"], "scanned": report["scanned"]}))
sys.exit(1 if report["count"] else 0)
