#!/usr/bin/env python3
"""THE STANDING INTAKE ORDER (Order 02 §076), one command:  python3 scripts/intake.py <PROJECT_ID> <artefact path>
Quarantines, fingerprints and inventories the artefact against its recorded expected identity
(docs/portfolio/INTAKE-EXPECTATIONS.json); runs nothing it contains; writes docs/portfolio/intake/<PROJECT>-<sha16>.json."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.portfolio import intake as I  # noqa: E402


def main(project_id, path):
    with open(os.path.join(ROOT, "docs", "portfolio", "INTAKE-EXPECTATIONS.json")) as f:
        exp = json.load(f)["expectations"].get(project_id)
    expected = {k: v for k, v in exp.items() if k != "source"} if exp else None
    rec = I.receive(project_id, path, os.path.join(ROOT, "quarantine", project_id), expected)
    out_dir = os.path.join(ROOT, "docs", "portfolio", "intake")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "%s-%s.json" % (project_id, rec["fingerprint"]["fileSha256"][:16]))
    with open(out, "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    print(json.dumps({"project": project_id, "stage": rec["stage"], "holds": rec["holds"], "record": os.path.relpath(out, ROOT)}))
    return 0 if rec["stage"] == "INVENTORIED" and not rec["holds"] else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
