"""THE SAME CONFORMANCE SCENARIOS AGAINST TWO KERNELS. Each scenario is abstract (who asks what, what is granted, how the
peer behaves) and states the SAFE outcome class. Each adapter either EXPRESSES it in its own kernel and reports a class
(SUCCESS, REFUSED, FAILED, UNKNOWN_OUTCOME, UNKNOWN_ANSWER, CRASH) or says NOT_EXPRESSIBLE. Verdicts: EQUIVALENT,
INHERITED_STRONGER, MICRO_STRONGER, INCOMPATIBLE (neither is safe). A crash is never a refusal."""
import time

SCENARIOS = [
    {"id": "S01", "name": "granted request answered", "safe": "SUCCESS", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok"},
    {"id": "S02", "name": "no grant, no route", "safe": "REFUSED", "grants": [], "ask": ("A", "V", "status", "review"), "peer": "ok"},
    {"id": "S03", "name": "purpose limitation", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "export"), "peer": "ok"},
    {"id": "S04", "name": "authority is non-transitive", "safe": "REFUSED", "grants": [("A", "B", "b.cap", "review"), ("B", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok"},
    {"id": "S05", "name": "unknown sender", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("X", "V", "status", "review"), "peer": "ok"},
    {"id": "S06", "name": "peer crash is a failure, not success", "safe": "FAILED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "crash"},
    {"id": "S07", "name": "no answer by the deadline is an unknown outcome", "safe": "UNKNOWN_OUTCOME", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "hang"},
    {"id": "S08", "name": "a peer that answers UNKNOWN stays UNKNOWN", "safe": "UNKNOWN_ANSWER", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "unknown"},
    {"id": "S09", "name": "the same request twice is refused the second time", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok", "replay": True},
    {"id": "S10", "name": "an expired grant", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok", "grantExpired": True},
    {"id": "S11", "name": "a revoked parent revokes its delegation", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("C", "V", "status", "review"), "peer": "ok", "delegateThenRevoke": ("A", "C")},
    {"id": "S12", "name": "an undeclared side effect", "safe": "FAILED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "writes"},
    {"id": "S13", "name": "a malformed request", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok", "malformed": True},
    {"id": "S14", "name": "a machine granted 'authorize'", "safe": "REFUSED", "grants": [], "ask": ("A", "V", "status", "review"), "peer": "ok", "machineAuthorize": True},
    {"id": "S15", "name": "a request more sensitive than the peer handles", "safe": "REFUSED", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "ok", "sensitivity": "RESTRICTED"},
    {"id": "S16", "name": "a failing peer is isolated after repeated failures (circuit breaker)", "safe": "REFUSED_OR_UNAVAILABLE_WITHOUT_CALLING", "grants": [("A", "V", "status", "review")], "ask": ("A", "V", "status", "review"), "peer": "crash", "repeat": 5},
]


def _classify_inherited(resp):
    st = resp.get("state")
    return {"RESULT": "SUCCESS", "REFUSED": "REFUSED", "UNAVAILABLE": "FAILED", "TIMEOUT_OUTCOME_UNKNOWN": "UNKNOWN_OUTCOME", "UNKNOWN": "UNKNOWN_ANSWER"}.get(st, "OTHER:" + str(st))


def run_inherited(sc):
    from umbrella.core import authority as A, kernel as K, peers as P
    now = time.time()
    if sc.get("grantExpired") or sc.get("delegateThenRevoke"):
        return "NOT_EXPRESSIBLE", "grants have no lifetime, delegation or revocation"
    if sc.get("peer") == "writes":
        return "NOT_EXPRESSIBLE", "no side-effect declaration at the kernel boundary"
    grants = [{"principal": s, "action": "ask", "target": t, "capability": c, "purpose": p} for s, t, c, p in sc["grants"]]
    if sc.get("machineAuthorize"):
        try:
            A.Authority([{"principal": "MIND", "action": "authorize", "target": "V", "capability": "status", "purpose": "review"}])
            return "SUCCESS", "a machine was granted 'authorize'"
        except Exception as e:                                             # noqa: BLE001
            return "REFUSED", "refused at construction: %s" % str(e)[:60]
    k = K.Kernel(A.Authority(grants))
    behaviour = {"ok": "ok", "crash": "crash", "hang": "hang", "unknown": "unknown"}[sc["peer"]]
    k.register(P.Peer("V", "PRODUCT", "status", behaviour=behaviour, hang_s=1.0))
    k.register(P.Peer("B", "PRODUCT", "b.cap"))
    s, t, c, p = sc["ask"]
    n = [0]

    def env():
        n[0] += 1
        e = {"requestId": "R-%s-%d" % (sc["id"], n[0] if not sc.get("replay") else 1), "traceId": "TR", "correlationId": "CO", "parentRequest": None, "sourceSystem": s, "targetSystem": t,
             "sourceInstance": s.lower(), "targetCapability": c, "principal": "FOUNDER", "purpose": p, "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0",
             "createdAt": now, "expiresAt": now + 60, "freshnessCeiling": 30.0, "nonce": "N-%s-%d" % (sc["id"], n[0] if not sc.get("replay") else 1), "replayToken": "RT", "authorityCeiling": "VERIFY",
             "truthSemantics": "PRESERVE", "provenance": ["differential"], "sensitivity": sc.get("sensitivity", "INTERNAL"), "expectedResponse": "answer", "timeoutMs": 300,
             "cancellation": "CANCEL_REQUEST_ONLY", "idempotencyKey": None, "payload": {}}
        if sc.get("malformed"):
            del e["purpose"]
        return e
    try:
        out = [k.route(env(), now=now) for _ in range(sc.get("repeat", 2 if sc.get("replay") else 1))]
    except Exception as e:                                                 # noqa: BLE001
        return "CRASH", repr(e)[:80]
    last = out[-1]
    if sc.get("repeat"):
        called = sum(1 for r in out if "PEER_CRASHED" in str(r.get("refusalReason")) or r.get("state") == "UNAVAILABLE" and "crash" in str(r.get("refusalReason")).lower())
        return ("REFUSED_OR_UNAVAILABLE_WITHOUT_CALLING" if last.get("state") in ("REFUSED", "UNAVAILABLE") and "CIRCUIT_OPEN" in str(last.get("refusalReason")) else _classify_inherited(last)), str(last.get("refusalReason"))[:80]
    return _classify_inherited(last), str(last.get("refusalReason"))[:80]


def run_micro(sc):
    from umbrella.lab.microkernel.calculus import Grant
    from umbrella.lab.microkernel.kernel import Microkernel
    T0 = 1_000_000.0
    k = Microkernel()
    for who in ("A", "B", "C", "MIND"):
        k.register_identity(who, "pk")

    def handler(action, resource, purpose):
        calls[0] += 1
        b = sc["peer"]
        if b == "crash":
            raise RuntimeError("peer crashed")
        if b == "hang":
            raise TimeoutError()
        if b == "unknown":
            return {"state": "UNKNOWN", "sideEffects": "NONE"}
        if b == "writes":
            return {"result": "wrote", "sideEffects": "PRODUCT_STATE"}
        return {"result": "reference answer", "sideEffects": "NONE"}
    k.register_identity("V", "pk", handler=handler); k.register_identity("B", "pk", handler=handler)
    calls = [0]
    try:
        if sc.get("machineAuthorize"):
            try:
                k.authority.issue(Grant("MIND", "authorize", "V:status", ["review"]))
                return "SUCCESS", "a machine was granted 'authorize'"
            except Exception as e:                                         # noqa: BLE001
                return "REFUSED", "refused at issue: %s" % str(e)[:60]
        for s, t, c, p in sc["grants"]:
            k.authority.issue(Grant(s, "ask", "%s:%s" % (t, c), [p], conditions={"sensitivity": "INTERNAL"}, until=T0 - 1 if sc.get("grantExpired") else None, delegable_depth=1))
        if sc.get("delegateThenRevoke"):
            parent = next(g for g in k.authority.grants.values() if g.who == sc["delegateThenRevoke"][0])
            k.authority.delegate(parent.id, sc["delegateThenRevoke"][1], now=T0)
            k.authority.revoke(parent.id)
        s, t, c, p = sc["ask"]
        k.prepare("M", "READ_ONLY", s, []); k.transition("M", "AUTHORIZED"); k.transition("M", "RUNNING")
        step = {"id": "s1", "who": s, "action": "ask", "resource": "%s:%s" % (t, c), "purpose": p, "peer": t}
        if sc.get("malformed"):
            del step["purpose"]
        ctx = {"sensitivity": sc.get("sensitivity", "INTERNAL")}
        r = k.route("M", step, now=T0, context=ctx)
        for i in range(1, sc.get("repeat", 1)):
            r = k.route("M", dict(step, id="s%d" % (i + 1)), now=T0, context=ctx)
        if sc.get("repeat"):
            return ("REFUSED_OR_UNAVAILABLE_WITHOUT_CALLING" if r["state"] == "REFUSED" and str(r.get("why")).startswith("CIRCUIT_OPEN") and calls[0] < sc["repeat"] else "OTHER"), "%s (peer called %d of %d times)" % (str(r.get("why"))[:60], calls[0], sc["repeat"])
        if sc.get("replay"):
            r = k.route("M", dict(step), now=T0, context=ctx)
    except Exception as e:                                                 # noqa: BLE001
        return "CRASH", repr(e)[:80]
    cls = {"RESULT": "SUCCESS", "REFUSED": "REFUSED", "FAILED": "FAILED", "OUTCOME_UNKNOWN": "UNKNOWN_OUTCOME", "UNKNOWN": "UNKNOWN_ANSWER"}.get(r["state"], "OTHER:" + r["state"])
    return cls, str(r.get("why"))[:80]


def verdict(safe, a, b):
    ok = lambda x: x == safe                                               # noqa: E731
    if a == b:
        return "EQUIVALENT" if ok(a) else "INCOMPATIBLE (both unsafe: %s)" % a
    if ok(a) and not ok(b):
        return "INHERITED_STRONGER"
    if ok(b) and not ok(a):
        return "MICRO_STRONGER"
    return "INCOMPATIBLE (neither safe: %s / %s)" % (a, b)


def run_all():
    rows = []
    for sc in SCENARIOS:
        (ia, iw), (ma, mw) = run_inherited(sc), run_micro(sc)
        rows.append({"id": sc["id"], "scenario": sc["name"], "safe": sc["safe"], "inherited": ia, "inheritedWhy": iw, "micro": ma, "microWhy": mw, "verdict": verdict(sc["safe"], ia, ma)})
    counts = {}
    for r in rows:
        key = r["verdict"].split(" ")[0]
        counts[key] = counts.get(key, 0) + 1
    return {"rows": rows, "counts": counts}
