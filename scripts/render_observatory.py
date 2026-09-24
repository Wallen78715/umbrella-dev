#!/usr/bin/env python3
"""Fill docs/observatory/template.html with evidence/observatory-snapshot.json -- and nothing else. The page draws
only what the snapshot holds; this script adds no fact of its own."""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "evidence", "observatory-snapshot.json")) as f:
    snap = json.load(f)
with open(os.path.join(ROOT, "docs", "observatory", "template.html")) as f:
    page = f.read()
data = json.dumps(snap, sort_keys=True).replace("</", "<\\/")
assert page.count("/*__SNAPSHOT__*/null") == 1
out = page.replace("/*__SNAPSHOT__*/null", data)
dest = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "observatory", "index.html")
with open(dest, "w") as f:
    f.write(out)
print(dest, len(out), "bytes")
