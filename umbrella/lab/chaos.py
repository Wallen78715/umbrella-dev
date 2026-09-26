"""CHAOS CAMPAIGN (Track 2 §070-§071): deterministic fault injection against reference peers (TEST PEER / SIMULATION).

A seeded generator decides, mission by mission, which peers crash, hang, refuse, start slowly, lose a response after
acting, or receive a duplicate delivery. After every mission the kernel's invariants are checked. Hung calls are
drained between missions and breakers never cool down within a campaign, so the same seed yields the same summary.
"""
import hashlib
import json
import random
import time

from ..core import authority as A, kernel as K, mission as M, monitor as MO, peers as P

PEERS = ["P%d" % i for i in range(5)]
BEHAVIOURS = ["ok", "ok", "ok", "crash", "hang", "refuse", "slow_start", "lose"]
FINAL_OR_WAIT = set(M.FINAL) | {"WAITING"}
_seq = [0]


def _envelope(mission, step, key):
    _seq[0] += 1                                                         # reset per campaign (D-T2-013)
    now = time.time()
    return {"requestId": "CH-%d" % _seq[0], "traceId": mission.id, "correlationId": mission.id, "parentRequest": None,
            "sourceSystem": "UMBRELLA", "targetSystem": step["target"], "sourceInstance": "chaos", "targetCapability": step["capability"],
            "principal": "FOUNDER", "purpose": "chaos", "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0",
            "createdAt": now, "expiresAt": now + 60, "freshnessCeiling": 30.0, "nonce": "CHN-%d" % _seq[0], "replayToken": "r",
            "authorityCeiling": "EXECUTE_WITH_HUMAN_APPROVAL", "truthSemantics": "PRESERVE", "provenance": [mission.id, step["id"]],
            "sensitivity": "INTERNAL", "expectedResponse": "receipt", "timeoutMs": step.get("timeoutMs", 40),
            "cancellation": "NOT_CANCELLABLE", "idempotencyKey": key, "payload": {}}


class RetryWithNewKey(M.Mission):
    """A DELIBERATE defect used to prove the campaign can say no: every retry gets a fresh idempotency key."""
    def run(self, kernel, envelope_for):
        return super().run(kernel, lambda m, s, k: envelope_for(m, s, k and "%s#%d" % (k, s["attempts"])))


def campaign(seed, missions=25, defect=None):
    rng = random.Random(seed)
    _seq[0] = 0
    k = K.Kernel(A.Authority([{"principal": "UMBRELLA", "action": "ask", "target": p, "capability": c, "purpose": "chaos"}
                              for p in PEERS for c in ("act", "cancel")]), failure_threshold=4, cooldown=10 ** 6, max_inflight=4)
    mon = MO.Monitor(k)
    peers = {p: P.ExternalService(p, "act", hang_s=0.08) for p in PEERS}
    for p in peers.values():
        k.register(p)
    states, violations, raised, replays = {}, [], 0, 0
    for i in range(missions):
        for p in peers.values():
            b = rng.choice(BEHAVIOURS)
            p.behaviour = {"lose": "ok"}.get(b, b)
            p.lose_first_response = b == "lose"
        steps = []
        for j in range(rng.randint(1, 3)):
            steps.append({"id": "s%d" % j, "target": rng.choice(PEERS), "capability": "act", "consequential": rng.random() < 0.6,
                          "idempotent": rng.random() < 0.5, "dependsOn": ["s%d" % (j - 1)] if j else []})
        cls = RetryWithNewKey if defect == "retry_new_key" else M.Mission
        m = cls("M%d-%d" % (seed, i), "chaos", steps)
        try:
            m.run(k, _envelope)
            if rng.random() < 0.3:                                           # a duplicate delivery on the wire
                dup = _envelope(m, dict(steps[0], id="duplicate-probe"), None)   # its own origin, never the step's
                k.route(dict(dup)); r = k.route(dict(dup)); replays += 1
                if "REPLAY_NONCE" not in str(r["refusalReason"]):
                    violations.append("REPLAY_ACCEPTED: %s" % m.id)
        except Exception as e:                                               # noqa: BLE001 -- I1: the kernel never raises
            raised += 1
            violations.append("KERNEL_RAISED: %s %r" % (m.id, e))
        deadline = time.time() + 2
        while any(k.inflight.count.get(p, 0) for p in PEERS) and time.time() < deadline:
            time.sleep(0.01)                                                 # drain hung calls: determinism
        st = [s["state"] for s in m.steps.values()]
        if m.state == "COMPLETED" and any(x != "SUCCEEDED" for x in st):
            violations.append("COMPLETED_WITH_UNFINISHED_STEPS: %s" % m.id)
        if m.state == "PARTIALLY_COMPLETED" and not any(s["state"] == "SUCCEEDED" and s.get("consequential") for s in m.steps.values()):
            violations.append("PARTIAL_WITHOUT_EFFECT: %s" % m.id)
        if m.state not in FINAL_OR_WAIT:
            violations.append("AMBIGUOUS_STATE: %s %s" % (m.id, m.state))
        states[m.state] = states.get(m.state, 0) + 1
    for p in peers.values():                                              # D-T2-015: per mission STEP, not per key
        for origin, n in p.effects_by_origin.items():
            if n > 1:
                violations.append("DOUBLE_EXECUTION: %s %s x%d" % (p.identity["systemId"], "/".join(origin), n))
    for t in k.trace:
        if t["state"] in ("REFUSED", "UNAVAILABLE", "TIMEOUT_OUTCOME_UNKNOWN") and not t.get("reason"):
            violations.append("REFUSAL_WITHOUT_CODE: %s" % t["requestId"])
    violations += ["MONITOR_INCIDENT: %s" % i["invariants"] for i in mon.incidents]
    codes = {}
    for t in k.trace:
        if t.get("reason"):
            c = t["reason"].split(":")[0]
            codes[c] = codes.get(c, 0) + 1
    summary = {"seed": seed, "missions": missions, "defect": defect, "missionStates": dict(sorted(states.items())),
               "refusalCodes": dict(sorted(codes.items())), "duplicateDeliveries": replays,
               "circuits": {p: k.breakers[p].state for p in sorted(k.breakers)}, "violations": violations, "kernelRaised": raised,
               "label": "TEST PEERS / SIMULATION"}
    summary["digest"] = hashlib.sha256(json.dumps({x: summary[x] for x in ("missionStates", "refusalCodes", "circuits", "violations")},
                                                  sort_keys=True).encode()).hexdigest()
    return summary
