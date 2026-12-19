"""MISSION COMPILER: INTENT -> VALIDATED EXECUTION GRAPH -> BOUNDED EXECUTION. This is where the labs join: grants come
from the COMPILED POLICY (Wave 5) into the CALCULUS (Wave 2); static analysis refuses an unsafe graph BEFORE execution
(missing capability, illegal authority, cycle, irreversible step without compensation, unavailable peer, stale
dependency, privacy violation, unsupported version, mission-type violation); a READ_ONLY graph cannot even contain a
write route; execution runs only a graph whose digest was bound at compile time, through the MICROKERNEL, recorded in
the CAUSAL GRAPH and the FLIGHT RECORDER (Wave 4). Failure-aware planning: primary, degraded, abort, escalation paths."""
import hashlib
import json

from ..microkernel.calculus import Grant
from ..microkernel.kernel import MISSION_TYPES, Microkernel
from ..temporal.engine import CausalGraph, FlightRecorder

REVERSIBILITY = ("READ_ONLY", "REVERSIBLE", "COMPENSATABLE", "IRREVERSIBLE", "OUTCOME_UNKNOWN")
BLOCKING = ("MISSING_CAPABILITY", "ILLEGAL_AUTHORITY", "CYCLE", "IRREVERSIBLE_WITHOUT_COMPENSATION", "UNAVAILABLE_PEER", "STALE_DEPENDENCY",
            "PRIVACY_VIOLATION", "UNSUPPORTED_VERSION", "TYPE_VIOLATION")


def grants_from_policy(guard, principal, capabilities, now):
    """The calculus's grants are derived from the compiled policy: a MAY rule yields a grant, a MAY_NOT never does, and
    the grant carries the policy version and digest so every later verdict can be traced to the policy in force."""
    out = []
    for cap in capabilities:
        v = guard.check(principal, cap["action"], cap["name"], cap["purpose"], now)
        if v["verdict"] == "ALLOW":
            r = next(r for r in guard.rules if r["id"] == v["rule"])
            out.append(Grant(principal, cap["action"], cap["name"], [cap["purpose"]], conditions={"policyDigest": guard.digest}, until=r["until"], side_effects=cap.get("sideEffects", "NONE")))
    return out


def compile_mission(intent, registry, guard, now, supported_versions=None):
    """intent = {purpose, type, requester, needs: [capability names], privacyPermits: [...]}. Returns a graph with
    findings; executable only when no BLOCKING finding exists."""
    supported_versions = supported_versions or {}
    mtype, who = intent["type"], intent["requester"]
    findings, steps = [], []
    allowed_actions = MISSION_TYPES[mtype]["actions"]
    for i, name in enumerate(intent["needs"]):
        cap = registry.get(name)
        if cap is None:
            findings.append({"code": "MISSING_CAPABILITY", "step": name}); continue
        step = {"id": "s%d" % i, "peer": cap["peer"], "capability": name, "action": cap["action"], "purpose": intent["purpose"], "dependsOn": list(cap.get("dependsOn", [])),
                "reversibility": cap.get("reversibility", "OUTCOME_UNKNOWN"), "compensation": cap.get("compensation"), "sideEffects": cap.get("sideEffects", "NONE"),
                "version": cap.get("version"), "dataClass": cap.get("dataClass", "PUBLIC"), "optional": bool(cap.get("optional")),
                "maxAge": intent.get("maxAge")}                                   # the mission's freshness requirement travels with every step
        if cap["action"] not in allowed_actions:
            findings.append({"code": "TYPE_VIOLATION", "step": name, "why": "a %s mission cannot %s" % (mtype, cap["action"])}); continue   # never placed in the graph
        if not cap.get("available", True):
            findings.append({"code": "UNAVAILABLE_PEER", "step": name})
        if cap.get("verifiedUntil") is not None and now >= cap["verifiedUntil"]:
            findings.append({"code": "STALE_DEPENDENCY", "step": name, "why": "verified until %s" % cap["verifiedUntil"]})
        if name in supported_versions and cap.get("version") not in supported_versions[name]:
            findings.append({"code": "UNSUPPORTED_VERSION", "step": name})
        if step["dataClass"] in ("SENSITIVE", "CHILD") and step["dataClass"] not in set(intent.get("privacyPermits", [])):
            findings.append({"code": "PRIVACY_VIOLATION", "step": name, "why": "%s data without a permit" % step["dataClass"]})
        if step["reversibility"] == "IRREVERSIBLE" and not step["compensation"]:
            findings.append({"code": "IRREVERSIBLE_WITHOUT_COMPENSATION", "step": name})
        v = guard.check(who, cap["action"], name, intent["purpose"], now)
        if v["verdict"] != "ALLOW":
            findings.append({"code": "ILLEGAL_AUTHORITY", "step": name, "why": v["why"]})
        steps.append(step)
    ids = {s["capability"] for s in steps}
    for s in steps:
        s["dependsOn"] = [d for d in s["dependsOn"] if d in ids]
    if _has_cycle(steps):
        findings.append({"code": "CYCLE", "step": "*"})
    blocking = [f for f in findings if f["code"] in BLOCKING]
    graph = {"intent": intent, "type": mtype, "requester": who, "steps": steps, "policyVersion": guard.version, "policyDigest": guard.digest,
             "findings": findings, "executable": not blocking, "state": "COMPILED" if not blocking else "REFUSED_BEFORE_EXECUTION",
             "paths": {"primary": [s["id"] for s in steps], "degraded": [s["id"] for s in steps if not s["optional"]],
                       "abort": "stop at the first non-RESULT step; nothing after it runs", "escalation": "OUTCOME_UNKNOWN or an IRREVERSIBLE step -> human decision before any retry",
                       "recovery": [s["compensation"] for s in steps if s["compensation"]]}}
    graph["digest"] = _digest(graph)
    return graph


def _digest(graph):
    """Covers the steps AND the analysis outcome: a forced 'executable' flag or an edited finding changes the digest."""
    return "sha256:" + hashlib.sha256(json.dumps({k: graph[k] for k in ("type", "requester", "steps", "policyVersion", "policyDigest", "findings", "executable", "state")}, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _has_cycle(steps):
    deps = {s["capability"]: set(s["dependsOn"]) for s in steps}
    done = set()
    for _ in range(len(deps) + 1):
        ready = [k for k, v in deps.items() if k not in done and v <= done]
        if not ready:
            break
        done.update(ready)
    return len(done) < len(deps)


def execute(graph, kernel, guard, now, causal=None, recorder=None):
    """Bounded execution of a compiled graph. Refuses anything not executable or whose digest no longer matches."""
    causal, recorder = causal or CausalGraph(), recorder or FlightRecorder()
    if _digest(graph) != graph.get("digest"):
        return {"state": "REFUSED", "why": "GRAPH_DIGEST_MISMATCH: the graph changed after compilation"}
    if not graph.get("executable") or graph.get("state") != "COMPILED":
        return {"state": "REFUSED", "why": "graph is not executable: %s" % [f["code"] for f in graph["findings"]]}
    if guard.digest != graph["policyDigest"]:
        return {"state": "REFUSED", "why": "POLICY_CHANGED_SINCE_COMPILATION"}
    mid = "M-" + graph["digest"][7:15]
    kernel.prepare(mid, graph["type"], graph["requester"], graph["steps"]); kernel.transition(mid, "AUTHORIZED"); kernel.transition(mid, "RUNNING")
    causal.add(mid + ":command", "COMMAND"); causal.add(mid + ":approval", "APPROVAL", causes=[mid + ":command"], policy=graph["policyVersion"]); causal.add(mid, "MISSION", causes=[mid + ":approval"])
    done, failed, results, outcome = set(), set(), [], "SUCCEEDED"
    degraded = bool(graph["intent"].get("degraded")) and graph["type"] in ("READ_ONLY", "ADVISORY", "VERIFY")   # §048: only missions without side effects may degrade
    for _ in range(len(graph["steps"]) + 1):
        ready = [s for s in graph["steps"] if s["id"] not in done and set(s["dependsOn"]) <= {x["capability"] for x in graph["steps"] if x["id"] in done and x["id"] not in failed}]
        for s in [s for s in graph["steps"] if s["id"] not in done and set(s["dependsOn"]) & {x["capability"] for x in graph["steps"] if x["id"] in failed}]:
            done.add(s["id"]); failed.add(s["id"]); results.append({"step": s["id"], "state": "SKIPPED", "why": "depends on a failed step"})
        if not ready:
            break
        for s in ready:
            r = kernel.route(mid, {"id": s["id"], "who": graph["requester"], "action": s["action"], "resource": s["capability"], "purpose": s["purpose"], "peer": s["peer"], "maxAge": s.get("maxAge")}, now=now, context={"policyDigest": guard.digest})
            rid = "%s:%s" % (mid, s["id"])
            causal.add(rid, "ROUTE", causes=[mid], state=r["state"])
            if r["state"] == "RESULT":
                causal.add(r["evidence"], "EVIDENCE", causes=[rid])
            recorder.record(requestId=rid, route="%s->%s" % (graph["requester"], s["peer"]), policyDecision=graph["policyVersion"], responseClass=r["state"], evidenceRefs=[r.get("evidence")] if r.get("evidence") else [], executionState=r["state"])
            results.append({"step": s["id"], "state": r["state"], "why": r.get("why")})
            done.add(s["id"])
            if r["state"] != "RESULT":
                outcome = {"OUTCOME_UNKNOWN": "OUTCOME_UNKNOWN", "UNKNOWN": "UNKNOWN"}.get(r["state"], "FAILED")   # an UNKNOWN answer is not a failure
                if not degraded or outcome == "OUTCOME_UNKNOWN" and graph["type"] != "READ_ONLY":
                    kernel.transition(mid, "OUTCOME_UNKNOWN" if outcome == "UNKNOWN" else outcome)
                    return {"state": outcome, "mission": mid, "results": results, "abortedAt": s["id"], "path": "abort"}
                failed.add(s["id"])                                          # degraded path: independent steps go on; nothing pretends this succeeded
    if failed:
        outcome = "PARTIALLY_SUCCEEDED" if any(x["state"] == "RESULT" for x in results) else "FAILED"
        kernel.transition(mid, "FAILED" if outcome == "FAILED" else "SUCCEEDED")   # the kernel's lifecycle has no partial state; the mission result does
        return {"state": outcome, "mission": mid, "results": results, "path": "degraded", "failedSteps": sorted(failed)}
    kernel.transition(mid, outcome)
    return {"state": outcome, "mission": mid, "results": results, "path": "primary"}
