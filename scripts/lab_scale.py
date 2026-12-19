#!/usr/bin/env python3
"""SCALE LAB (§041): 10 / 100 / 1000 synthetic peers through discovery, policy compilation and evaluation, mission
compilation and execution; times and sizes recorded WITH the environment. No 'internet scale' claims."""
import json, os, platform, resource, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.lab.synthetic import universe as U  # noqa: E402
from umbrella.lab.missions import compiler as MC  # noqa: E402
from umbrella.lab.policy.compiler import compile_policy  # noqa: E402
from umbrella.lab.temporal.engine import CausalGraph, FlightRecorder  # noqa: E402

def timed(fn):
    t = time.perf_counter(); r = fn(); return round((time.perf_counter() - t) * 1000, 2), r

out = {"record": "UMBRELLA 2 SCALE LAB", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "environment": {"os": platform.platform(), "python": platform.python_version(), "machine": platform.machine()}, "runs": []}
for n in (10, 100, 1000):
    uni = U.generate(n)
    row = {"peers": n, "ms": {}}
    row["ms"]["generate"], _ = timed(lambda: U.generate(n))
    row["ms"]["kernel"], k = timed(lambda: U.kernel_for(uni))
    row["ms"]["discover"], found = timed(lambda: U.discover(uni, ".status"))
    row["ms"]["policyCompile"], gs = timed(lambda: U.guards(uni))
    policy = {"version": "P-ALL", "rules": [{"id": "reads", "principal": "AUDITOR", "may": ["read"], "mayNot": ["write"], "resources": [], "purposes": ["audit"]}]}
    g = compile_policy(policy)
    row["ms"]["policyEval1000"], _ = timed(lambda: [g.check("AUDITOR", "read", c, "audit", 1_000_000.0) for c in list(uni["registry"])[:1000]])
    needs = list(uni["registry"])[:min(n, 200)]
    intent = {"purpose": "audit", "type": "READ_ONLY", "requester": "AUDITOR", "needs": needs, "degraded": True, "maxAge": 60}
    row["ms"]["missionCompile"], graph = timed(lambda: MC.compile_mission(intent, uni["registry"], g, 1_000_000.0))
    causal, rec = CausalGraph(), FlightRecorder(capacity=10_000)
    executable = [c for c in needs if uni["registry"][c]["available"]]
    intent2 = dict(intent, needs=executable)
    graph2 = MC.compile_mission(intent2, uni["registry"], g, 1_000_000.0)
    row["ms"]["missionExecute"], result = timed(lambda: MC.execute(graph2, k, g, 1_000_000.0, causal, rec))
    row.update({"discovered": len(found), "compileFindings": {f["code"]: sum(1 for x in graph["findings"] if x["code"] == f["code"]) for f in graph["findings"]}, "executed": len(result.get("results", [])),
                "outcome": result["state"], "causalNodes": len(causal.nodes), "recorderRecords": len(rec.records), "peakRssMiB": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)})
    out["runs"].append(row)
json.dump(out, open(os.path.join(ROOT, "evidence", "lab-scale.json"), "w"), indent=1)
for r in out["runs"]:
    print("peers %5d | %s | executed %d outcome %s | causal %d | rss %.0f MiB" % (r["peers"], " ".join("%s=%sms" % (k, v) for k, v in r["ms"].items()), r["executed"], r["outcome"], r["causalNodes"], r["peakRssMiB"]))
