#!/usr/bin/env python3
"""MACHINE-READABLE LIMITATIONS + ENVIRONMENT FINGERPRINT (UMBRELLA 2 §112, §189). Derived, never hand-written.
    python3 scripts/limitations.py            -> writes LIMITATIONS.json at the repository root"""
import glob, json, os, platform, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella import paths  # noqa: E402

needs = {}
for f in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
    s = open(f).read()
    for m in re.finditer(r"@needs\(([^)]*)\)\nclass (\w+)", s):
        needs["%s.%s" % (os.path.basename(f)[:-3], m.group(2))] = sorted(x.strip("'\" ") for x in m.group(1).split(","))
    if "paths.require(" in s and "def setUpModule" in s:
        needs[os.path.basename(f)[:-3] + " (module)"] = re.findall(r'paths\.require\(([^)]*)\)', s)[0].replace('"', "").replace(" ", "").split(",")
lim = {"record": "LIMITATIONS -- machine-readable (UMBRELLA 2 §189); regenerate with scripts/limitations.py", "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "environment": {"os": platform.platform(), "python": platform.python_version(), "machine": platform.machine(), "timezone": time.tzname, "locale": os.environ.get("LANG", "unset")},
       "realProductArtifacts": paths.available(),
       "testsRequiringRealArtifacts": needs,
       "statements": ["LINUX_ONLY: proofs have run on this environment only; no other platform is claimed",
                      "REAL_PRODUCT_TESTS_SKIP_WITHOUT_ARTIFACTS: %d test classes/modules skip with EXTERNAL_ARTIFACT_MISSING when the named artefacts are absent (the artefact set per class is a conservative union; a class may need fewer)" % len(needs),
                      "NO_INDEPENDENT_REVIEW: every proof is builder-run", "NO_PRODUCTION_KEY: PRODUCTION_FOUNDER_KEY = NOT_CONFIGURED; test keys only",
                      "SYNTHETIC_FIXTURES_POLICY: UMBRELLA 2 does not use Collection 1's real products except frozen intake packages (§106); the real-artefact tests above are inherited from the candidate and stay until replaced by synthetic fixtures"]}
json.dump(lim, open(os.path.join(ROOT, "LIMITATIONS.json"), "w"), indent=1)
print("LIMITATIONS.json: %d artefacts (%d present), %d real-artefact test groups" % (len(lim["realProductArtifacts"]), sum(1 for v in lim["realProductArtifacts"].values() if v["present"]), len(needs)))
