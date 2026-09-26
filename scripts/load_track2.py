#!/usr/bin/env python3
"""TRACK 2 LOAD AND PERFORMANCE (§078-§079): measured on this developer machine with reference peers -- NOT a claim
about production scale. Writes evidence/perf-track2.json."""
import json, os, platform, statistics, sys, tempfile, threading, time, tracemalloc
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from umbrella.core import authority as A, envelope as E, kernel as K, mission as M, peers as P  # noqa: E402

_n = [0]


def env(target, cap="act", timeout_ms=2000, key=None, parent=None):
    _n[0] += 1
    t = time.time()
    return {"requestId": "L%d" % _n[0], "traceId": "load", "correlationId": "load", "parentRequest": parent, "sourceSystem": "UMBRELLA",
            "targetSystem": target, "sourceInstance": "load", "targetCapability": cap, "principal": "FOUNDER", "purpose": "load",
            "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0", "createdAt": t, "expiresAt": t + 600,
            "freshnessCeiling": 600.0, "nonce": "LN%d" % _n[0], "replayToken": "r", "authorityCeiling": "ADVISORY",
            "truthSemantics": "PRESERVE", "provenance": ["load"], "sensitivity": "INTERNAL", "expectedResponse": "x",
            "timeoutMs": timeout_ms, "cancellation": "NOT_CANCELLABLE", "idempotencyKey": key, "payload": {}}


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p / 100.0 * len(xs)))] * 1000, 3)


def kernel(peers, **kw):
    g = [{"principal": "UMBRELLA", "action": "ask", "target": p.identity["systemId"], "capability": c, "purpose": p2}
         for p in peers for c in p.capabilities for p2 in ("load", "mission")]
    k = K.Kernel(A.Authority(g), **kw)
    for p in peers:
        k.register(p)
    return k


def main():
    out = {"label": "developer machine, reference peers (TEST PEER / SIMULATION) -- not production scale",
           "environment": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()}}
    k = kernel([P.Peer("OK", "PRODUCT", "act")])
    lat = []
    for _ in range(2000):
        e = env("OK"); t = time.perf_counter(); k.route(e); lat.append(time.perf_counter() - t)
    out["routeLatencyMs"] = {"n": 2000, "mean": round(statistics.mean(lat) * 1000, 3), "p50": pct(lat, 50), "p95": pct(lat, 95), "p99": pct(lat, 99)}
    k = kernel([P.ExternalService("X%d" % i, "act") for i in range(3)])
    tracemalloc.start()
    ml = []
    for i in range(300):
        m = M.Mission("LM%d" % i, "mission", [{"id": "s%d" % j, "target": "X%d" % j, "capability": "act", "dependsOn": ["s%d" % (j - 1)] if j else []} for j in range(3)])
        t = time.perf_counter()
        m.run(k, lambda mm, s, key: dict(env(s["target"], key=key), purpose="mission"))
        ml.append(time.perf_counter() - t)
    peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
    out["missionLatencyMs"] = {"n": 300, "steps": 3, "mean": round(statistics.mean(ml) * 1000, 3), "p95": pct(ml, 95)}
    out["memoryPeakMiB_300_missions"] = round(peak / 1048576, 2)
    k = kernel([P.Peer("OK", "PRODUCT", "act")])
    done = []

    def worker():
        for _ in range(50):
            done.append(k.route(env("OK"))["state"])
    t = time.perf_counter()
    th = [threading.Thread(target=worker) for _ in range(16)]
    [x.start() for x in th]; [x.join() for x in th]
    el = time.perf_counter() - t
    out["concurrentRoutes"] = {"threads": 16, "routes": len(done), "answered": done.count("RESULT"),
                               "refusedWithBackpressure": done.count("UNAVAILABLE"), "otherStates": len(done) - done.count("RESULT") - done.count("UNAVAILABLE"),
                               "perSecond": round(len(done) / el, 1), "note": "16 threads against the default in-flight bound of 8: refusals are the bound working"}
    k = kernel([P.Peer("SLOW", "PRODUCT", "act", behaviour="hang", hang_s=0.1)], max_inflight=4, failure_threshold=10 ** 6)
    peak_inflight, states, stop = [0], [], threading.Event()

    def sampler():
        while not stop.is_set():
            peak_inflight[0] = max(peak_inflight[0], k.inflight.count.get("SLOW", 0)); time.sleep(0.001)
    s = threading.Thread(target=sampler); s.start()
    th = [threading.Thread(target=lambda: states.append(k.route(env("SLOW", timeout_ms=20))["state"])) for _ in range(32)]
    [x.start() for x in th]; [x.join() for x in th]
    time.sleep(0.25); stop.set(); s.join()
    out["backpressureUnderConcurrency"] = {"threads": 32, "limit": 4, "maxObservedInFlight": peak_inflight[0], "boundHeld": peak_inflight[0] <= 4,
                                           "refusedOrUnknown": {x: states.count(x) for x in sorted(set(states))}}
    d = tempfile.mkdtemp(prefix="load-replay-")
    g = E.DurableReplayGuard(os.path.join(d, "replay.log"))
    rl = []
    for _ in range(1000):
        e = env("OK"); t = time.perf_counter(); E.validate_request(e, g); rl.append(time.perf_counter() - t)
    out["durableReplayCheckMs"] = {"n": 1000, "mean": round(statistics.mean(rl) * 1000, 3), "p95": pct(rl, 95), "note": "fsync per accepted request"}
    import shutil; shutil.rmtree(d, ignore_errors=True)
    with open(os.path.join(ROOT, "evidence", "perf-track2.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print(json.dumps(out, indent=1))
    return 0 if out["backpressureUnderConcurrency"]["boundHeld"] and out["concurrentRoutes"]["otherStates"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
