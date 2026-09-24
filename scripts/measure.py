#!/usr/bin/env python3
"""MEASURE, DON'T ASSUME. Wall-clock latency of real crossings on the machine it runs on; writes
evidence/performance.json. Numbers describe this builder machine only -- not a deployment, not a guarantee."""
import json, os, platform, statistics, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_mesh import Mesh, F  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20


def timed(fn):
    out = []
    for _ in range(N):
        t = time.perf_counter()
        r = fn()
        out.append((time.perf_counter() - t) * 1000)
        assert r, "a measured call returned nothing"
    s = sorted(out)
    return {"n": N, "median_ms": round(statistics.median(s), 2), "p90_ms": round(s[int(0.9 * (N - 1))], 2),
            "max_ms": round(s[-1], 2)}


m = Mesh(nodes=("TEST-NODE-A", "TEST-NODE-B"))
try:
    m.route("R-A-B", "TEST-NODE-A", "TEST-NODE-B")
    cap = m.grant("R-A-B", uses=10 * N)

    def edge_read():
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap)
        return r["outcome"] == "COMPLETE"

    def edge_write():               # machine time only: the Founder's signature is made in-process, instantly
        r = m.send("TEST-NODE-A", "TEST-NODE-B", cap, op="write_note", payload={"n": time.time()})
        return m.fabric.confirm(F.sign_challenge(m.fk, r["challenge"]))["outcome"] == "COMPLETE"

    def mind_ask():
        return m.ask_mind()["outcome"] == "ANSWERED"

    m.ask_mind()                    # MIND builds its demo project lazily; do not time that once-only cost
    res = {"edge_to_edge_read": timed(edge_read), "edge_to_edge_write_with_founder_confirmation": timed(edge_write),
           "mind_ask_through_whiteboxx_gate": timed(mind_ask)}
finally:
    m.destroy()
res["environment"] = {"python": platform.python_version(), "machine": platform.machine(),
                      "note": "builder sandbox; single machine; processes over local pipes; no network"}
os.makedirs(os.path.join(ROOT, "evidence"), exist_ok=True)
with open(os.path.join(ROOT, "evidence", "performance.json"), "w") as f:
    json.dump(res, f, indent=1, sort_keys=True)
print(json.dumps({k: v for k, v in res.items() if k != "environment"}))
