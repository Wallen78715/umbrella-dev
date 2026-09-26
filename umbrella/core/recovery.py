"""RECOVERY (Track 2 §059-§061, §080-§081): restore is not authorization -- and restore is not forgetting.

A snapshot is HISTORICAL. It is written atomically (temp file, fsync, rename) and sealed with a digest; a torn or
tampered snapshot is refused whole, never half-loaded, and the previous good one survives an interrupted write.
restore(): peers come back KNOWN_NOT_CONNECTED; every approval comes back NEEDS_REVALIDATION; a mission that was in
flight comes back RECOVERED_NEEDS_REVIEW and never resumes by itself; decisions already spent STAY spent.
catastrophic_reset() needs a verified Founder decision; it keeps the evidence inventory and audit and clears only
transient state.
"""
import json
import os
import time

from .. import founder_keys
from ..canonical import digest
from .mission import Mission

IN_FLIGHT = ("RUNNING", "WAITING", "VALIDATED", "AUTHORIZED")


class SnapshotCorrupt(ValueError):
    pass


class RecoveryRefused(ValueError):
    pass


def snapshot(kernel, missions, approvals=None, evidence_refs=(), now=None):
    body = {"kind": "UMBRELLA_FEDERATION_SNAPSHOT", "version": 1, "takenAt": time.time() if now is None else now,
            "historical": True,
            "peers": [dict(p.identity, capabilities=sorted(p.capabilities)) for p in kernel.peers.values()],
            "circuits": {sid: {"state": b.state, "failures": b.failures, "lastError": b.last_error}
                         for sid, b in kernel.breakers.items()},
            "missions": [{"id": m.id, "purpose": m.purpose, "state": m.state, "reason": m.reason, "history": m.history,
                          "approvals": m.approvals, "maxCalls": m.max_calls, "calls": m.calls,
                          "steps": [{k: v for k, v in m.steps[sid].items() if k != "events"} for sid in m.order]}
                         for m in missions],
            "spentDecisions": sorted(approvals.spent) if approvals else [],
            "evidenceRefs": list(evidence_refs), "audit": list(kernel.trace)}
    body["sha256"] = digest(body)
    return body


def write_atomic(path, snap, _crash_before_rename=False):
    tmp = "%s.tmp-%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(snap, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    if _crash_before_rename:                                          # test hook: a crash between write and rename
        raise OSError("simulated crash before rename")
    os.replace(tmp, path)
    dfd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def load(path):
    try:
        with open(path) as f:
            snap = json.load(f)
    except (ValueError, OSError) as e:
        raise SnapshotCorrupt("unreadable snapshot: %s" % e)
    body = {k: v for k, v in snap.items() if k != "sha256"}
    if snap.get("sha256") != digest(body):
        raise SnapshotCorrupt("snapshot digest mismatch: tampered or torn")
    return snap


def restore(snap):
    """Rebuild state from a snapshot as HISTORY: nothing connected, nothing authorized, nothing resumed, nothing forgotten."""
    peers = {p["systemId"]: {"identity": p, "state": "KNOWN_NOT_CONNECTED"} for p in snap["peers"]}
    missions = []
    for ms in snap["missions"]:
        m = Mission(ms["id"], ms["purpose"], [{k: v for k, v in s.items() if k not in ("state", "attempts")} for s in ms["steps"]],
                    max_calls=ms["maxCalls"])
        for s in ms["steps"]:
            m.steps[s["id"]].update(state=s["state"], attempts=s.get("attempts", 0))
        m.history = list(ms["history"]) + ["RESTORED"]
        m.calls = ms["calls"]
        m.revalidate = sorted(ms["approvals"])                        # §060: every earlier approval must be granted again
        m.approvals = {}
        if ms["state"] in IN_FLIGHT:
            m.state, m.reason = "RECOVERED_NEEDS_REVIEW", "was %s when the snapshot was taken" % ms["state"]
        else:
            m.state, m.reason = ms["state"], ms["reason"]
        missions.append(m)
    return {"restoredFrom": snap["takenAt"], "current": False, "peers": peers, "missions": missions,
            "spentDecisions": set(snap["spentDecisions"]),             # never forgotten: no replay after restore
            "historicalCircuits": snap["circuits"], "evidenceRefs": snap["evidenceRefs"], "audit": snap["audit"]}


def resume(mission, reviewed_by_decision, registry, now=None):
    """A recovered mission continues only after a verified Founder review of exactly this mission."""
    why = founder_keys.verify(registry, reviewed_by_decision, {"missionId": mission.id, "action": "RESUME_AFTER_RECOVERY"}, now=now)
    if why:
        raise RecoveryRefused("UNVERIFIED: " + ", ".join(why))
    if mission.state == "RECOVERED_NEEDS_REVIEW":
        mission.state = "CREATED"
        mission.history.append("REVIEWED_AFTER_RECOVERY")
    return mission


def catastrophic_reset(state, decision, registry, now=None):
    why = founder_keys.verify(registry, decision, {"action": "CATASTROPHIC_RESET"}, now=now)
    if why:
        raise RecoveryRefused("CATASTROPHIC_RESET needs a verified Founder decision: " + ", ".join(why))
    return {"reset": True, "peers": {sid: dict(p, state="KNOWN_NOT_CONNECTED") for sid, p in state["peers"].items()},
            "missions": [], "spentDecisions": set(state["spentDecisions"]), "evidenceRefs": list(state["evidenceRefs"]),
            "audit": list(state["audit"]) + [{"event": "CATASTROPHIC_RESET", "decisionId": decision["decision"]["decisionId"]}]}
