"""TRACK-2 ENGINEERING CONSOLE (Track 2 §086-§088, §090): the kernel's state, derived from what it recorded.

console() lists peers (identity, artefact, label, health, circuit), refusals counted by their CODE, missions,
approvals waiting and degraded peers. explain_route() answers "why did the kernel call X?" by walking the recorded
trace -- caller, capability, purpose, principal, outcome, reason -- and adds no words of its own. Read-only.
"""
from . import control


def _code(reason):
    return (reason or "").split(":")[0].strip() or None


def console(kernel, missions=()):
    h = control.health(kernel)
    refusals = {}
    for t in kernel.trace:
        if t["state"] in ("REFUSED", "UNAVAILABLE", "TIMEOUT_OUTCOME_UNKNOWN") and t.get("reason"):
            code = _code(t["reason"])
            if code in ("ENVELOPE", "AUTHORITY"):                          # keep the inner code: ENVELOPE: REPLAY_NONCE
                code = code + ":" + _code(t["reason"].split(":", 1)[1])
            refusals[code] = refusals.get(code, 0) + 1
    peers = {sid: {"artifact": p.identity["artifact"], "label": p.identity.get("label"), "role": p.identity["role"],
                   **h.get(sid, {"availability": "UNKNOWN", "circuit": "NO_TRAFFIC"})} for sid, p in kernel.peers.items()}
    return {"peers": peers, "refusalsByCode": refusals,
            "missions": [{"id": m.id, "state": m.state, "reason": m.reason} for m in missions],
            "approvalsWaiting": [m.id for m in missions if m.state == "WAITING" and str(m.reason).startswith("WAITING_FOR_HUMAN")],
            "degraded": sorted(sid for sid, v in h.items() if v["availability"] in ("FAILING", "DISCONNECTED") or v["circuit"] == "OPEN"),
            "note": "derived from the kernel's own trace; read-only"}


def explain_route(kernel, request_id):
    """The recorded chain that led to request_id, root first; every value is copied from the trace."""
    by_id = {}
    for t in kernel.trace:
        if t.get("requestId"):
            by_id.setdefault(t["requestId"], []).append(t)
    if request_id not in by_id:
        return {"requestId": request_id, "explanation": "NOT_IN_TRACE"}
    chain, cur = [], request_id
    while cur and cur in by_id:
        first, last = by_id[cur][0], by_id[cur][-1]
        chain.append({"requestId": cur, "caller": first["from"], "called": first["to"], "capability": first["capability"],
                      "purpose": first.get("purpose"), "principal": first.get("principal"), "outcome": last["state"],
                      "reason": last.get("reason")})
        cur = first.get("parent")
    return {"requestId": request_id, "chain": list(reversed(chain))}
