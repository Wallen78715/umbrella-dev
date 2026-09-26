"""MISSION COMPILER AND DRY RUN (Track 2 §083-§085).

compile_mission() turns a mission definition into a validated plan BEFORE anything runs: every step's capability
exists on its registered peer, the caller holds an explicit grant for exactly that capability and purpose, the step
graph has no cycle, every approval point is named, and every consequential step declares its degraded path. An
invalid plan is never executed. dry_run() shows what WOULD happen -- routes, permissions, systems, blockers -- and is
labelled SIMULATION / DRY RUN; it calls no peer and writes nothing to the trace.
"""
DEGRADED_PATHS = ("WAIT_FOR_HUMAN", "FAIL_MISSION", "SKIP_OPTIONAL")
LABEL = "SIMULATION / DRY RUN"


def compile_mission(defn, kernel, source="UMBRELLA"):
    steps, problems, plan = {s["id"]: s for s in defn["steps"]}, [], []
    for s in defn["steps"]:
        peer = kernel.peers.get(s["target"])
        if peer is None or s["capability"] not in peer.capabilities:
            problems.append("NO_SUCH_CAPABILITY: %s/%s" % (s["target"], s["capability"]))
        verdict, why = kernel.authority.decide(source, "ask", s["target"], s["capability"], defn["purpose"])
        if verdict != "ALLOW":
            problems.append("NO_AUTHORITY: %s -> %s" % (s["id"], why))
        for d in s.get("dependsOn", []):
            if d not in steps:
                problems.append("UNKNOWN_DEPENDENCY: %s needs %s" % (s["id"], d))
        if s.get("consequential") and s.get("onUnavailable") not in DEGRADED_PATHS:
            problems.append("NO_DEGRADED_PATH: consequential step %s must declare onUnavailable %s" % (s["id"], DEGRADED_PATHS))
        plan.append({"step": s["id"], "route": "%s -> %s/%s" % (source, s["target"], s["capability"]),
                     "purpose": defn["purpose"], "approvalPoint": bool(s.get("approval")),
                     "consequential": bool(s.get("consequential")), "onUnavailable": s.get("onUnavailable")})
    state, cyc = {}, []

    def visit(n, path):
        if state.get(n) == 1:
            cyc.append(" -> ".join(path + [n]))
            return
        if state.get(n) == 2 or n not in steps:
            return
        state[n] = 1
        for d in steps[n].get("dependsOn", []):
            visit(d, path + [n])
        state[n] = 2
    for n in steps:
        visit(n, [])
    problems += ["CYCLE: %s" % c for c in cyc]
    return {"missionId": defn["id"], "valid": not problems, "problems": problems, "plan": plan,
            "approvalPoints": [p["step"] for p in plan if p["approvalPoint"]],
            "systems": sorted({s["target"] for s in defn["steps"]})}


def dry_run(defn, kernel, source="UMBRELLA"):
    c = compile_mission(defn, kernel, source)
    return dict(c, label=LABEL, executed=False,
                blockers=c["problems"] + ["APPROVAL_REQUIRED: %s" % s for s in c["approvalPoints"]])


def run_compiled(defn, kernel, envelope_for, mission_cls):
    """Execute only a plan that compiled clean; otherwise nothing runs."""
    c = compile_mission(defn, kernel)
    if not c["valid"]:
        return None, c
    return mission_cls(defn["id"], defn["purpose"], defn["steps"]).run(kernel, envelope_for), c
